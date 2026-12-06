#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Make the fixture documents the inventory is captured over in each document state (D02 T01 §36).

    python scripts/make-word-state-fixtures.py [--state <name> ...]

For each state of scripts/lib/word_states.py (all of them by default) the script makes one small document in a
hidden Word of its own, saves it under fixtures/word-states/ of the scratch folder (OFFICE_SCRATCH), brings it into
its state, opens it again and asks Word whether it is in that state. A fixture Word does not confirm is deleted and
fails the run. It writes nowhere else, changes no setting of Word, adds nothing to Word's list of recent files, and
quits only the Word it started: when that instance holds a document the script did not make, it is left running and
the run fails. Exit 0: every fixture asked for is made and confirmed. Exit 1: one was not, or the run was refused.
Exit 2: wrong arguments, or Word could not be driven.
"""
from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
import threading
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import word_states  # noqa: E402  (scripts/lib, on the path above)
from office_com import Refused, installed_build, own_process, reference_build  # noqa: E402
from process_tree import end_by_id  # noqa: E402  (the one place a tool may end a process tree, D00 T03 §54)

NAME = "make-word-state-fixtures"
NO_ALERTS, DISCARD = 0, 0  # wdAlertsNone; wdDoNotSaveChanges
LIMIT = 180.0  # seconds the whole run may take: a hidden Word that waits on something never says so


def end_own_word(pid):
    """End the Word this script started, with what that Word started itself (a Protected View process). Called
    only while the script holds a handle to that process, so the id cannot have passed to another."""
    end_by_id(pid)


def remove(path):
    """Delete a fixture of an earlier run. A read-only one is made writable first; a missing one is no fault."""
    try:
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)
    except FileNotFoundError:
        pass


def mark_from_internet(path, zone):
    """Give the file the zone mark a download carries: its own Zone.Identifier stream."""
    with open(f"{path}:Zone.Identifier", "w", encoding="ascii", newline="") as stream:
        stream.write(f"[ZoneTransfer]\r\nZoneId={int(zone)}\r\n")


class CertStore:
    """Short-lived self-signed certificate lifecycle in CurrentUser\\My (D02 T01 §47, owner decision 49).

    Every operation targets the exact certificate thumbprint, logical CNG key name (`KeyName`), and per-run
    `FriendlyName` tag created by this run, never a subject-name wildcard, so any pre-existing foreign certificate
    or key (even with the same subject) is never touched. Both certificate and private key are deleted on every
    exit path (including mid-creation failure or timeout) and verified absent."""

    def __init__(self, timeout=45.0):
        self.timeout = timeout

    def create(self, subject=word_states.SIGNER_SUBJECT, minutes=15, tag=None, key_name=None) -> dict:
        run_tag = tag or f"rizonesoft-office-inventory-{uuid.uuid4().hex}"
        run_key = key_name or run_tag
        subj = subject.replace("'", "''")
        tag_esc = run_tag.replace("'", "''")
        key_esc = run_key.replace("'", "''")
        ps = (
            "$cp = [System.Security.Cryptography.CngKeyCreationParameters]::new(); "
            "$cp.KeyUsage = [System.Security.Cryptography.CngKeyUsages]::Signing; "
            "$cp.Provider = [System.Security.Cryptography.CngProvider]::MicrosoftSoftwareKeyStorageProvider; "
            "$cp.Parameters.Add([System.Security.Cryptography.CngProperty]::new('Length', [BitConverter]::GetBytes([int]2048), [System.Security.Cryptography.CngPropertyOptions]::None)); "
            f"$k = [System.Security.Cryptography.CngKey]::Create([System.Security.Cryptography.CngAlgorithm]::Rsa, '{key_esc}', $cp); "
            "$rsa = [System.Security.Cryptography.RSACng]::new($k); "
            f"$req = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new('{subj}', $rsa, "
            "[System.Security.Cryptography.HashAlgorithmName]::SHA256, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1); "
            "$req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new("
            "[System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::DigitalSignature, $true)); "
            "$oids = [System.Security.Cryptography.OidCollection]::new(); "
            "$oids.Add([System.Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.3')) | Out-Null; "
            "$req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($oids, $false)); "
            "$now = [DateTimeOffset]::UtcNow; "
            f"$c = $req.CreateSelfSigned($now.AddMinutes(-1), $now.AddMinutes({int(minutes)})); "
            f"$c.FriendlyName = '{tag_esc}'; "
            "$store = [System.Security.Cryptography.X509Certificates.X509Store]::new('My', 'CurrentUser'); "
            "$store.Open('ReadWrite'); "
            "try { $store.Add($c) } finally { $store.Close() }; "
            "Write-Output ($c.Thumbprint + '|' + $k.KeyName)"
        )
        proc = subprocess.run(["pwsh", "-NoProfile", "-Command", ps],
                              capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            detail = (proc.stderr.strip().splitlines() or ["no message"])[0]
            raise Refused(f"could not create short-lived signing certificate: {detail}")
        lines = [ln.strip() for ln in proc.stdout.splitlines() if "|" in ln]
        if not lines:
            raise Refused("could not read thumbprint and key name of created signing certificate")
        thumb, got_key = [part.strip() for part in lines[-1].split("|", 1)]
        if not thumb or got_key != run_key:
            raise Refused("created signing certificate did not report expected thumbprint and logical CNG key name")
        return {"thumbprint": thumb, "key_name": run_key, "subject": subject, "tag": run_tag}

    def sign_docx(self, path, cert: dict) -> None:
        p = str(path).replace("'", "''")
        thumb = cert["thumbprint"].replace("'", "''")
        ps = (
            "Add-Type -AssemblyName WindowsBase; "
            "Add-Type -AssemblyName System.Security; "
            "Add-Type -AssemblyName System.Xml; "
            "$store = New-Object System.Security.Cryptography.X509Certificates.X509Store('My', 'CurrentUser'); "
            "$store.Open('ReadOnly'); "
            "try { "
            f"$found = $store.Certificates.Find([System.Security.Cryptography.X509Certificates.X509FindType]::FindByThumbprint, '{thumb}', $false); "
            "if ($found.Count -ne 1) { throw ('expected 1 cert by thumbprint, found ' + $found.Count) } "
            "$cert = $found[0]; "
            f"$pkg = [System.IO.Packaging.Package]::Open('{p}', [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite); "
            "try { "
            "$dsm = New-Object System.IO.Packaging.PackageDigitalSignatureManager($pkg); "
            "$dsm.CertificateOption = [System.IO.Packaging.CertificateEmbeddingOption]::InSignaturePart; "
            "$alg = 'http://www.w3.org/2001/04/xmlenc#sha256'; "
            "$dsm.HashAlgorithm = $alg; "
            "$parts = New-Object 'System.Collections.Generic.List[System.Uri]'; "
            "$rels = New-Object 'System.Collections.Generic.List[System.IO.Packaging.PackageRelationshipSelector]'; "
            "foreach ($part in $pkg.GetParts()) { "
            "  $u = $part.Uri.ToString(); "
            "  if ($u -notlike '/_xmlsignatures*' -and $u -notlike '*.rels' -and $u -notlike '/docProps/*') { $parts.Add($part.Uri) } "
            "} "
            "foreach ($rel in $pkg.GetRelationships()) { "
            "  if ($rel.RelationshipType -like '*/officeDocument') { "
            "    $rels.Add((New-Object System.IO.Packaging.PackageRelationshipSelector($rel.SourceUri, [System.IO.Packaging.PackageRelationshipSelectorType]::Id, $rel.Id))) "
            "  } "
            "} "
            "$docPart = $pkg.GetPart([System.Uri]'/word/document.xml'); "
            "foreach ($rel in $docPart.GetRelationships()) { "
            "  $rels.Add((New-Object System.IO.Packaging.PackageRelationshipSelector($rel.SourceUri, [System.IO.Packaging.PackageRelationshipSelectorType]::Id, $rel.Id))) "
            "} "
            "$xml = New-Object System.Xml.XmlDocument; "
            "$xml.LoadXml('<SignatureProperties xmlns=\"http://www.w3.org/2000/09/xmldsig#\">"
            "<SignatureProperty Id=\"idOfficeV1Details\" Target=\"#idPackageSignature\">"
            "<SignatureInfoV1 xmlns=\"http://schemas.microsoft.com/office/2006/digsig\">"
            "<SetupID>{00000000-0000-0000-0000-000000000000}</SetupID>"
            "<SignatureText></SignatureText><SignatureImage></SignatureImage>"
            "<SignatureComments></SignatureComments>"
            "<ManifestHashAlgorithm>http://www.w3.org/2001/04/xmlenc#sha256</ManifestHashAlgorithm>"
            "</SignatureInfoV1></SignatureProperty></SignatureProperties>'); "
            "$obj = New-Object System.Security.Cryptography.Xml.DataObject; "
            "$obj.Id = 'idOfficeObject'; $obj.Data = $xml.ChildNodes; "
            "$ref = New-Object System.Security.Cryptography.Xml.Reference('#idOfficeObject'); "
            "$ref.DigestMethod = $alg; "
            "$objs = New-Object 'System.Collections.Generic.List[System.Security.Cryptography.Xml.DataObject]'; $objs.Add($obj); "
            "$refs = New-Object 'System.Collections.Generic.List[System.Security.Cryptography.Xml.Reference]'; $refs.Add($ref); "
            "$dsm.Sign($parts, $cert, $rels, 'idPackageSignature', $objs, $refs) | Out-Null "
            "} finally { $pkg.Close() } "
            "} finally { $store.Close() }"
        )
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                              capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            detail = (proc.stderr.strip().splitlines() or ["no message"])[0]
            raise Refused(f"could not sign fixture {Path(path).name}: {detail}")

    def delete(self, cert: dict) -> None:
        thumb = (cert.get("thumbprint") or "").replace("'", "''")
        key_name = (cert.get("key_name") or "").replace("'", "''")
        tag = (cert.get("tag") or "").replace("'", "''")
        steps = []
        if thumb:
            steps.append(
                f"$path = 'Cert:\\CurrentUser\\My\\{thumb}'; "
                "if (Test-Path -LiteralPath $path) { "
                "$c = Get-Item -LiteralPath $path; "
                "$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c); "
                "if ($rsa -is [System.Security.Cryptography.RSACng]) { $rsa.Key.Delete() } "
                "Remove-Item -LiteralPath $path -Force "
                "}"
            )
        if tag:
            steps.append(
                f"Get-ChildItem Cert:\\CurrentUser\\My | Where-Object {{ $_.FriendlyName -eq '{tag}' }} | ForEach-Object {{ "
                "$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($_); "
                "if ($rsa -is [System.Security.Cryptography.RSACng]) { $rsa.Key.Delete() } "
                "Remove-Item -LiteralPath ('Cert:\\CurrentUser\\My\\' + $_.Thumbprint) -Force "
                "}"
            )
        if key_name:
            steps.append(
                f"if ([System.Security.Cryptography.CngKey]::Exists('{key_name}')) {{ "
                f"$k = [System.Security.Cryptography.CngKey]::Open('{key_name}'); $k.Delete() }}"
            )
        if not steps:
            return
        proc = subprocess.run(["pwsh", "-NoProfile", "-Command", "; ".join(steps)],
                              capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            detail = (proc.stderr.strip().splitlines() or ["no message"])[0]
            raise Refused(f"could not delete owned signing certificate/key ({thumb or tag}): {detail}")

    def verify_absent(self, cert: dict) -> list:
        thumb = (cert.get("thumbprint") or "").replace("'", "''")
        key_name = (cert.get("key_name") or "").replace("'", "''")
        tag = (cert.get("tag") or "").replace("'", "''")
        if not key_name or (not thumb and not tag):
            return ["cannot verify certificate/key absence without logical CNG key name and certificate identity"]
        cert_expr = f"Test-Path -LiteralPath 'Cert:\\CurrentUser\\My\\{thumb}'" if thumb else "$false"
        key_expr = f"[System.Security.Cryptography.CngKey]::Exists('{key_name}')"
        tag_expr = (f"(@(Get-ChildItem Cert:\\CurrentUser\\My | Where-Object {{ $_.FriendlyName -eq '{tag}' }}).Count -gt 0)"
                    if tag else "$false")
        ps = (
            f"$hasCert = {cert_expr}; "
            f"$hasKey = {key_expr}; "
            f"$hasTag = {tag_expr}; "
            "Write-Output ($hasCert.ToString() + '|' + $hasKey.ToString() + '|' + $hasTag.ToString())"
        )
        proc = subprocess.run(["pwsh", "-NoProfile", "-Command", ps],
                              capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            detail = (proc.stderr.strip().splitlines() or ["no message"])[0]
            return [f"could not verify certificate/key removal ({detail})"]
        lines = [ln.strip() for ln in proc.stdout.splitlines() if "|" in ln]
        if not lines:
            return ["could not read certificate/key absence check output"]
        parts = [p.strip().lower() for p in lines[-1].split("|")]
        if len(parts) != 3 or any(p not in ("true", "false") for p in parts):
            return [f"unexpected certificate/key absence check output: {lines[-1]!r}"]
        has_cert, has_key, has_tag = [p == "true" for p in parts]
        problems = []
        if has_cert:
            problems.append(f"owned certificate {thumb} still present in CurrentUser\\My")
        if has_key:
            problems.append(f"owned CNG private key {key_name} still present")
        if has_tag:
            problems.append(f"owned certificate tagged {tag} still present in CurrentUser\\My")
        return problems


def make(app, state, path, made, mark=mark_from_internet, cert_store=None):
    """Make the state's fixture at `path`: a new document of the script's own, saved, brought into its state and
    closed. While a document or a window of the script's is open, the call that closes it stands in `made`, so
    whatever a failure leaves open can be closed and the instance is known to hold nothing else."""
    doc = app.Documents.Add()

    def close():
        doc.Close(SaveChanges=DISCARD)
    made.append(close)
    try:
        doc.Content.InsertAfter(word_states.TEXT)
        doc.SaveAs2(str(path), FileFormat=state["format"], AddToRecentFiles=False)
        for name, value in state["set"]:
            setattr(doc, name, value)
        if state["set"] and not doc.Saved:  # marking as final saves by itself; the other properties do not
            doc.Save()
    finally:
        close()
        made.remove(close)
    if state.get("signed"):
        store = cert_store if cert_store is not None else CertStore()
        tag = f"rizonesoft-office-inventory-{uuid.uuid4().hex}"
        cert = {"thumbprint": "", "key_name": tag, "subject": word_states.SIGNER_SUBJECT, "tag": tag}
        cleanup_err = None
        signed_ok = False
        try:
            cert = store.create(word_states.SIGNER_SUBJECT, tag=tag, key_name=tag)
            store.sign_docx(path, cert)
            signed_ok = True
        finally:
            if not signed_ok:
                remove(path)
            try:
                store.delete(cert)
            except Exception as exc:
                cleanup_err = str(exc)
            leftovers = store.verify_absent(cert)
            if cleanup_err or leftovers:
                remove(path)
                detail = "; ".join(([cleanup_err] if cleanup_err else []) + list(leftovers))
                raise Refused(f"owned signing certificate/key cleanup failed: {detail}")
    if state.get("attribute") == "read-only":
        os.chmod(path, stat.S_IREAD)
    if state.get("zone") is not None:
        mark(path, state["zone"])


def confirm(app, state, path, made, verify_package=word_states.verify_ooxml_signature):
    """What Word says of the fixture, opened as its state is opened, that is not what the state needs (a list of
    lines, empty when it is confirmed). The fixture is closed again without saving."""
    before = int(app.Documents.Count)
    if state["view"] == "protected":
        if int(app.ProtectedViewWindows.Count):
            return ["a Protected View window was open before the fixture was"]
        window = app.ProtectedViewWindows.Open(str(path), AddToRecentFiles=False)

        def close_window():
            window.Close()
        made.append(close_window)
        try:
            wrong = []
            if int(app.Documents.Count) != before:
                wrong.append("it opened among the documents, not in Protected View")
            if int(app.ProtectedViewWindows.Count) != 1:
                wrong.append(f"{int(app.ProtectedViewWindows.Count)} Protected View windows are open, not one")
            return wrong
        finally:
            close_window()
            made.remove(close_window)
    doc = app.Documents.Open(str(path), AddToRecentFiles=False, ConfirmConversions=False)

    def close():
        doc.Close(SaveChanges=DISCARD)
    made.append(close)
    try:
        wrong = word_states.unconfirmed(state, lambda name: getattr(doc, name))
        if state.get("signed"):
            wrong += word_states.signature_problems(doc, verify_package=verify_package, path=path)
        if int(app.Documents.Count) != before + 1:
            wrong.append(f"the instance holds {int(app.Documents.Count)} documents with it open, not {before + 1}")
        return wrong
    finally:
        close()
        made.remove(close)


def run(states, root=None, dispatch=None, owner=own_process, wait=60.0, mark=mark_from_internet, say=print,
        limit=LIMIT, end=end_own_word, cert_store=None, verify_package=word_states.verify_ooxml_signature):
    """Make and confirm each state's fixture, under the scratch folder `root`, in a hidden Word of our own. Returns
    the names of the states that were not made or not confirmed. Raises Refused when the instance cannot be left
    as it must be, and when Word does not answer within `limit` seconds: a hidden Word that waits on a dialog
    would hold the run for good, so its process, which is the script's own, is ended and the run fails. The limit
    runs from the start to the moment the instance has been quit and seen to exit: closing what a failure left
    open, counting what the instance holds and quitting it are calls to Word like any other."""
    if dispatch is None:
        import win32com.client
        dispatch = win32com.client.DispatchEx
    word_states.folder(root).mkdir(parents=True, exist_ok=True)
    app = dispatch("Word.Application")
    proc, failed, made, foreign, failure, gone = None, [], [], None, None, False
    expired, current = [], []

    def expire():
        expired.append(True)
        if proc is not None:  # its handle is held, so the id is still this process's
            end(proc.pid)
    timer = threading.Timer(limit, expire)
    timer.daemon = True
    timer.start()
    try:
        try:  # from here on the instance is ours to quit, whatever fails
            app.Visible = False
            app.DisplayAlerts = NO_ALERTS
            first = app.Documents.Add()  # the instance's first window, whose process is the one to watch

            def close_first():
                first.Close(SaveChanges=DISCARD)
            made.append(close_first)
            proc = owner(app)
            close_first()
            made.remove(close_first)
            for state in states:
                path = word_states.inside(word_states.fixture(state, root), root)
                current[:] = [path]
                remove(path)
                try:
                    make(app, state, path, made, mark, cert_store=cert_store)
                    wrong = confirm(app, state, path, made, verify_package=verify_package)
                except Refused:
                    remove(path)
                    raise
                except Exception as exc:  # COM raises its own error types: the state was not made
                    wrong = [f"Word could not make it ({type(exc).__name__}: {exc})"]
                if expired:
                    break  # Word was ended: what it answered after that is no answer
                if wrong:
                    remove(path)
                    failed.append(state["name"])
                    say(f"{NAME}: {state['name']} is not a fixture of its state and was deleted: "
                        + "; ".join(wrong), file=sys.stderr)
                else:
                    say(f"{state['name']}: {path}")
                    current[:] = []  # made and confirmed: it is kept whatever happens later
        except Exception as exc:  # kept until the instance is seen to: what is left running is said first
            failure = exc
        if not expired:
            try:
                for close in list(made):  # what a failure left open: the script's own, and nothing else
                    try:
                        close()
                    except Exception:
                        pass  # counted just below: an instance that still holds anything is not quit
                foreign = int(app.Documents.Count) + int(app.ProtectedViewWindows.Count)
            except Exception:
                foreign = None  # unknown is not none: an instance whose contents are unknown is not quit
            try:
                if foreign == 0 and not expired:
                    app.Quit(SaveChanges=DISCARD)
            except Exception as exc:
                failure = failure or exc
            gone = foreign == 0 and not expired and proc is not None and proc.exited(wait)
    finally:
        timer.cancel()
        ended = pid = None
        if proc is not None:
            pid = proc.pid
            if expired:
                ended = proc.exited(wait)
            proc.close()
    if expired:
        for path in current:
            remove(path)  # the fixture that was being made when Word stopped answering is not kept
        if pid is None:
            raise Refused(f"Word did not answer within {limit:.0f} s, before its process was identified; nothing "
                          f"was ended, and an instance of Word may be left running")
        raise Refused(f"Word did not answer within {limit:.0f} s; the instance the script started (pid {pid}) "
                      + ("was ended" if ended else "was told to end and is still running")
                      + (", and the fixture it was making is deleted" if current else ""))
    after = f" (after {type(failure).__name__}: {failure})" if failure is not None else ""
    if foreign != 0:
        raise Refused((f"the Word instance the script started still holds {foreign} document(s) or Protected View "
                       "window(s) it could not close or did not make" if foreign
                       else "the script could not see what its Word instance still holds")
                      + f"; it is left running and is not quit{after}")
    if failure is not None:
        raise failure
    if pid is None:
        raise Refused("the Word instance's process was never identified, so its exit cannot be confirmed")
    if not gone:
        raise Refused(f"the Word instance the script started (pid {pid}) did not exit")
    return failed


def main(argv=None, runner=run, build=reference_build, installed=installed_build, root=None):
    parser = argparse.ArgumentParser(prog=NAME, description=__doc__.split("\n\n")[0])
    parser.add_argument("--state", action="append", choices=word_states.NAMES,
                        help="a state to make (default: every state)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    wanted = [s for s in word_states.STATES if not args.state or s["name"] in args.state]
    try:
        expected = build()
    except (OSError, ValueError, Refused) as exc:
        print(f"{NAME}: no reference build ({exc})", file=sys.stderr)
        return 1
    if installed() != expected:  # asked before Word is started: a fixture is of the reference build
        print(f"{NAME}: the installed build {installed()} is not the reference {expected}; record a new reference "
              "first", file=sys.stderr)
        return 1
    try:
        failed = runner(wanted, root)
    except (Refused, word_states.Invalid) as exc:
        print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # COM raises its own error types; any of them means Word did not run for us
        print(f"{NAME}: Word could not be driven ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    if failed:
        print(f"{NAME}: {len(failed)} of {len(wanted)} fixtures were not made: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"{len(wanted)} fixtures made and confirmed in {word_states.folder(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
