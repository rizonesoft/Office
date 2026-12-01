#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Commit a TODO section's work whole or not at all (D00 T03 §64).

    python scripts/section-commit.py --ref "D00 T03 §64" -F <message-file> <path> [<path> ...]

Stages the requested paths together with the section's own findings file and triage file whenever either has changes,
refuses (exit 2) before touching the index when another file is already staged, when a requested path is already
partially staged, or when a protected directory (`todo/`, `docs/reviews/`, `design/inventory/`) would be left with
unstaged, untracked or ignored changes the pre-commit hook refuses, runs `git commit` with all git and hook output
passed through unfiltered on stderr, restores the exact pre-call index on any failure or interrupt after staging
begins, and prints only the new commit's short SHA on stdout on success.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from lib import lessons, process_tree, todo_graph

PROTECTED_DIRS = ("todo/", "docs/reviews/", "design/inventory/")
TRIGGER_DIRS = ("todo/", "design/inventory/")
COMMIT_SHA_RE = re.compile(r"^\[[^\]]+\s+([0-9a-f]{4,64})\]", re.MULTILINE)
INTERRUPT_GRACE_SECONDS = 5.0


class Refused(Exception):
    """Pre-commit validation failure: exit 2 with the reason on stderr."""


def _git(root, *args, check=True, input_bytes=None, env=None):
    return subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(root), *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=check,
        env=env,
    )


def _git_paths(root, *args):
    done = _git(root, *args, check=False)
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"git {' '.join(args)} failed: {msg}")
    raw = done.stdout.decode("utf-8", errors="replace")
    return [entry for entry in raw.split("\0") if entry]


def _resolve_root(repo_arg):
    target = Path(repo_arg).resolve() if repo_arg else Path.cwd().resolve()
    done = subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(target), "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"not a git repository: {target} ({msg})")
    return Path(done.stdout.decode("utf-8", errors="replace").strip()).resolve()


def _normalize_path(root, raw_path, base=None):
    anchor = Path(base).resolve() if base is not None else Path.cwd().resolve()
    joined = raw_path if os.path.isabs(raw_path) else os.path.join(str(anchor), raw_path)
    normed = Path(os.path.normpath(joined))
    # Resolve parent so Windows 8.3 short paths match `root`, without dereferencing a leaf symlink.
    if normed.name:
        full = normed.parent.resolve() / normed.name
    else:
        full = normed.resolve()
    try:
        rel = full.relative_to(root).as_posix()
    except ValueError:
        raise Refused(f"path is outside the repository: {raw_path}") from None
    if not rel or rel == ".":
        raise Refused(f"path names the repository root, not a file: {raw_path}")
    return rel, full


def _is_tracked(root, rel):
    done = _git(root, "ls-files", "--error-unmatch", "--", rel, check=False)
    return done.returncode == 0


def _has_working_changes(root, rel):
    if _git_paths(root, "diff", "--name-only", "-z", "--", rel):
        return True
    if _git_paths(root, "ls-files", "--others", "-z", "--", rel):
        return True
    return False


def _expand_requested(root, raw_paths, base=None):
    resolved = []
    seen = set()
    for raw in raw_paths:
        rel, full = _normalize_path(root, raw, base=base)
        if full.is_dir() and not full.is_symlink():
            changed = _git_paths(root, "diff", "--name-only", "-z", "--", rel)
            changed += _git_paths(root, "ls-files", "--others", "--exclude-standard", "-z", "--", rel)
            if not changed:
                raise Refused(f"directory has no unstaged or untracked changes: {raw}")
            for item in sorted(set(changed)):
                if item not in seen:
                    seen.add(item)
                    resolved.append(item)
            continue
        if not full.is_symlink() and not full.exists() and not _is_tracked(root, rel):
            raise Refused(f"path does not exist and is not tracked: {raw}")
        if rel not in seen:
            seen.add(rel)
            resolved.append(rel)
    return resolved


def _section_records(root, ref):
    try:
        findings_rel = todo_graph.section_findings(root, ref)
    except Exception as exc:
        raise Refused(f"invalid --ref {ref!r}: {exc}") from None
    try:
        exists = todo_graph.section_exists(root, ref)
    except Exception as exc:
        raise Refused(f"cannot verify --ref {ref!r}: {exc}") from None
    if not exists:
        raise Refused(f"section does not exist in todo/: {ref}")
    try:
        triage_rel = lessons.triage_path(root, findings_rel).relative_to(root).as_posix()
    except Exception as exc:
        raise Refused(f"cannot resolve triage path for {ref!r}: {exc}") from None
    return findings_rel, triage_rel


def _validate_message_file(msg_arg):
    path = Path(msg_arg)
    if not path.is_file():
        raise Refused(f"message file not found: {msg_arg}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Refused(f"message file cannot be read as UTF-8: {msg_arg}: {exc}") from None
    if not text.strip():
        raise Refused(f"message file is empty: {msg_arg}")
    return path.resolve()


def _intent_to_add_paths(root, paths):
    """Paths in `paths` currently marked intent-to-add (`git add -N`, porcelain status ' A')."""
    if not paths:
        return set()
    done = _git(root, "status", "--porcelain=v1", "-z", "--", *paths, check=False)
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"cannot read git status: {msg}")
    found = set()
    tokens = done.stdout.decode("utf-8", errors="replace").split("\0")
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if "R" in xy or "C" in xy:
            i += 1  # skip original path token
        if xy == " A":
            found.add(path)
    return found


def _snapshot_index(root, paths):
    """Capture exact index entries and intent-to-add flags for `paths` before staging."""
    if not paths:
        return {}, set()
    done = _git(root, "ls-files", "--stage", "-z", "--", *paths, check=False)
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"cannot read git index: {msg}")
    entries = {}
    for record in done.stdout.decode("utf-8", errors="replace").split("\0"):
        if not record:
            continue
        meta, _, path = record.partition("\t")
        if path:
            entries.setdefault(path, []).append(meta)
    ita = _intent_to_add_paths(root, paths)
    return entries, ita


def _restore_index(root, paths, pre_entries, pre_ita):
    """Restore `paths` in the git index to their exact pre-call entries without touching the working tree."""
    errors = []
    to_remove = [p for p in paths if p not in pre_entries or p in pre_ita]
    if to_remove:
        done = _git(root, "update-index", "--force-remove", "--", *to_remove, check=False)
        if done.returncode != 0:
            msg = done.stderr.decode("utf-8", errors="replace").strip()
            errors.append(f"update-index --force-remove failed: {msg}")
    lines = []
    for path in paths:
        if path in pre_ita:
            continue
        for meta in pre_entries.get(path, ()):
            lines.append(f"{meta}\t{path}\0")
    if lines:
        payload = "".join(lines).encode("utf-8")
        done = _git(root, "update-index", "-z", "--index-info", check=False, input_bytes=payload)
        if done.returncode != 0:
            msg = done.stderr.decode("utf-8", errors="replace").strip()
            errors.append(f"update-index --index-info failed: {msg}")
    if pre_ita:
        ita_list = [p for p in paths if p in pre_ita]
        if ita_list:
            done = _git(root, "add", "-N", "--", *ita_list, check=False)
            if done.returncode != 0:
                msg = done.stderr.decode("utf-8", errors="replace").strip()
                errors.append(f"git add -N restore failed: {msg}")
    if errors:
        raise Refused("rollback failed to restore index cleanly: " + "; ".join(errors))


def _stderr_for_subprocess():
    """Return `sys.stderr` when backed by a real OS file descriptor (for live streaming), else `subprocess.PIPE`."""
    fileno = getattr(sys.stderr, "fileno", None)
    if not callable(fileno):
        return subprocess.PIPE
    try:
        fd = fileno()
    except (OSError, ValueError):
        return subprocess.PIPE
    if not (isinstance(fd, int) and fd >= 0):
        return subprocess.PIPE
    buf = getattr(sys.stderr, "buffer", None)
    if buf is not None:
        buf.flush()
    sys.stderr.flush()
    return sys.stderr


def _active_index_path(root):
    """Resolve the caller's active Git index path (default `.git/index` or `GIT_INDEX_FILE`), preserving trailing
    spaces by stripping only line endings."""
    done = _git(root, "rev-parse", "--path-format=absolute", "--git-path", "index", check=False)
    if done.returncode != 0:
        raise Refused("could not resolve git index path")
    return Path(done.stdout.decode("utf-8", errors="surrogateescape").rstrip("\r\n"))


def _committed_blobs(root, sha, paths):
    """Return `{path: (mode, blob_sha)}` for `paths` in commit `sha` (absent for deleted paths)."""
    if not paths:
        return {}
    done = _git(root, "ls-tree", "-z", sha, "--", *paths, check=False)
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"cannot read committed tree {sha}: {msg}")
    found = {}
    for record in done.stdout.decode("utf-8", errors="replace").split("\0"):
        if not record:
            continue
        meta, _, path = record.partition("\t")
        parts = meta.split()
        if len(parts) >= 3 and path:
            found[path] = (parts[0], parts[2])
    return found


def _staged_blobs(entries):
    """Extract `{path: (mode, blob_sha)}` from `_snapshot_index` entries."""
    blobs = {}
    for path, metas in entries.items():
        if metas:
            parts = metas[0].split()
            if len(parts) >= 2:
                blobs[path] = (parts[0], parts[1])
    return blobs


class _IndexLock:
    """Hold `<real_index>.lock` in the parent Python process via Git's `O_CREAT | O_EXCL` protocol while the
    child `git commit --only` runs against a private temporary index copy.

    Because the parent process owns `<real_index>.lock`, force-killing a stuck child `git` process always
    releases our own lock cleanly in `release()`, no concurrent Git process can race on `real_index` during
    the hook or post-commit sync, and any pre-existing foreign lock is refused without touching it.
    """

    def __init__(self, real_index):
        self.real_index = real_index
        self.lock_path = Path(str(real_index) + ".lock")
        self.fd = None
        self.lock_id = None
        self.published = False

    def acquire(self):
        try:
            self.fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
        except FileExistsError:
            raise Refused(f"git index is locked ({self.lock_path}); another git process may be running") from None
        try:
            st = os.fstat(self.fd)
            self.lock_id = (st.st_dev, st.st_ino)
        except BaseException:
            self.release()
            raise

    def publish_from(self, updated_index_path):
        data = updated_index_path.read_bytes()
        with os.fdopen(self.fd, "wb") as lock_file:
            self.fd = None
            lock_file.write(data)
            lock_file.flush()
        os.replace(self.lock_path, self.real_index)
        self.published = True

    def release(self):
        acquired = (self.fd is not None) or (self.lock_id is not None)
        if self.fd is not None:
            try:
                os.close(self.fd)
            finally:
                self.fd = None
        if acquired and not self.published:
            try:
                if self.lock_id is None:
                    self.lock_path.unlink(missing_ok=True)
                else:
                    cur_st = os.stat(self.lock_path)
                    if (cur_st.st_dev, cur_st.st_ino) == self.lock_id:
                        self.lock_path.unlink(missing_ok=True)
            except OSError:
                pass
            self.lock_id = None


def _run_git_commit(cmd, commit_stderr, env=None, landed=None):
    """Run `git commit` inside a process tree so an interrupt stops git and every hook child cleanly.

    Runs against a private temporary index copy (via `env["GIT_INDEX_FILE"]`), so force-killing a stuck commit
    or hook can never leave a stale `<active-index>.lock` on the repository's real index and never unlinks a
    concurrent writer's lock.
    """
    tree = process_tree.Tree()
    tree.__enter__()
    exited = False
    child = None

    def _close_tree(ignore_interrupt=False):
        nonlocal exited
        if exited:
            return
        if not ignore_interrupt:
            exited = True
            tree.end()
            tree.__exit__(None, None, None)
            return
        try:
            tree.end()
            tree.__exit__(None, None, None)
            exited = True
        except KeyboardInterrupt:
            try:
                tree.end()
                tree.__exit__(None, None, None)
            except KeyboardInterrupt:
                pass
            exited = True

    try:
        child = tree.start(cmd, stdout=subprocess.PIPE, stderr=commit_stderr, env=env)
        out_chunks, err_chunks = [], []
        if landed is not None:
            landed["chunks"] = out_chunks

        def _drain(stream, bucket):
            if stream is None:
                return
            try:
                data = stream.read()
                if data:
                    bucket.append(data)
            finally:
                stream.close()

        t_out = threading.Thread(target=_drain, args=(child.stdout, out_chunks), daemon=True)
        t_out.start()
        t_err = None
        if commit_stderr is subprocess.PIPE:
            t_err = threading.Thread(target=_drain, args=(child.stderr, err_chunks), daemon=True)
            t_err.start()

        try:
            while child.poll() is None:
                try:
                    child.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
        except KeyboardInterrupt as kb:
            if os.name != "nt":
                try:
                    os.killpg(child.pid, signal.SIGINT)
                except ProcessLookupError:
                    pass
            deadline = time.monotonic() + INTERRUPT_GRACE_SECONDS
            while child.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    child.wait(timeout=min(0.1, remaining))
                except subprocess.TimeoutExpired:
                    pass
            if child.poll() is None:
                if os.name != "nt":
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        child.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        pass
                _close_tree()
                try:
                    child.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    pass
                t_out.join(timeout=2.0)
                if t_err is not None:
                    t_err.join(timeout=2.0)
                raise kb from None
            if child.returncode == 0:
                if landed is not None:
                    landed["ok"] = True
                _close_tree(ignore_interrupt=True)
                try:
                    t_out.join(timeout=2.0)
                    if t_err is not None:
                        t_err.join(timeout=2.0)
                except KeyboardInterrupt:
                    pass
                out_bytes = b"".join(out_chunks)
                if landed is not None:
                    landed["out"] = out_bytes
                return subprocess.CompletedProcess(cmd, 0, out_bytes, b"".join(err_chunks))
            _close_tree()
            t_out.join(timeout=2.0)
            if t_err is not None:
                t_err.join(timeout=2.0)
            raise

        if child.returncode == 0:
            if landed is not None:
                landed["ok"] = True
            _close_tree(ignore_interrupt=True)
            try:
                t_out.join(timeout=2.0)
                if t_err is not None:
                    t_err.join(timeout=2.0)
            except KeyboardInterrupt:
                pass
            out_bytes = b"".join(out_chunks)
            if landed is not None:
                landed["out"] = out_bytes
            return subprocess.CompletedProcess(cmd, 0, out_bytes, b"".join(err_chunks))
        _close_tree()
        t_out.join(timeout=2.0)
        if t_err is not None:
            t_err.join(timeout=2.0)
        return subprocess.CompletedProcess(cmd, child.returncode, b"".join(out_chunks), b"".join(err_chunks))
    finally:
        if child is not None and child.returncode == 0 and landed is not None:
            try:
                t_out.join(timeout=2.0)
            except KeyboardInterrupt:
                pass
            landed["ok"] = True
        if not exited:
            _close_tree(ignore_interrupt=True)


def _write_stderr_bytes(data):
    if not data:
        return
    buf = getattr(sys.stderr, "buffer", None)
    if buf is not None:
        buf.write(data)
        buf.flush()
    else:
        sys.stderr.write(data.decode("utf-8", errors="replace"))
        sys.stderr.flush()


def _stage_paths(root, paths):
    """Stage paths one by one so any failure stops immediately and triggers rollback."""
    for path in paths:
        done = _git(root, "add", "-A", "--", path, check=False)
        _write_stderr_bytes(done.stdout)
        _write_stderr_bytes(done.stderr)
        if done.returncode != 0:
            msg = done.stderr.decode("utf-8", errors="replace").strip()
            raise Refused(f"failed to stage {path}: {msg}")


def _extract_commit_sha(commit_stdout):
    match = COMMIT_SHA_RE.search(commit_stdout)
    if not match:
        raise Refused("commit succeeded but its short SHA could not be read from git commit output")
    return match.group(1)


def run_commit(args):
    root = _resolve_root(args.repo)
    msg_path = _validate_message_file(args.file)
    findings_rel, triage_rel = _section_records(root, args.ref)
    base = root if args.repo else Path.cwd()
    requested = _expand_requested(root, args.paths, base=base)

    # Disable rename detection so both the deleted source and added destination appear separately.
    already_staged = set(_git_paths(root, "diff", "--cached", "--no-renames", "--name-only", "-z"))

    target_list = list(requested)
    target_set = set(target_list)
    for rec in (findings_rel, triage_rel):
        if rec not in target_set and (rec in already_staged or _has_working_changes(root, rec)):
            target_list.append(rec)
            target_set.add(rec)

    if not target_list:
        raise Refused("nothing to commit: pass at least one path or have changes in the section's findings or triage file")

    strangers = sorted(p for p in already_staged if p not in target_set)
    if strangers:
        raise Refused("unrelated paths are already staged: " + ", ".join(strangers))

    partially_staged = []
    for path in sorted(already_staged & target_set):
        if _git_paths(root, "diff", "--name-only", "-z", "--", path):
            partially_staged.append(path)
    if partially_staged:
        raise Refused("requested paths are already partially staged: " + ", ".join(partially_staged))

    commit_paths = target_set | already_staged
    triggers_protected = any(p.startswith(TRIGGER_DIRS) for p in commit_paths)
    if triggers_protected:
        offenders = []
        for directory in PROTECTED_DIRS:
            unstaged = _git_paths(root, "diff", "--name-only", "-z", "--", directory)
            untracked = _git_paths(root, "ls-files", "--others", "-z", "--", directory)
            for item in sorted(set(unstaged) | set(untracked)):
                if item not in target_set:
                    offenders.append(item)
        if offenders:
            raise Refused(
                "protected directories have unstaged or untracked changes not in this commit: "
                + ", ".join(sorted(set(offenders)))
            )

    pre_entries, pre_ita = _snapshot_index(root, target_list)
    mutated = False
    tmp_dir_ctx = None
    index_lock = None
    commit_proc = None
    landed = {}
    try:
        mutated = True
        _stage_paths(root, target_list)
        staged_entries, _ = _snapshot_index(root, target_list)
        # Hold `<real_index>.lock` in the parent process while `git commit --only` runs against a private
        # copy of `real_index`: force-killing a stuck child `git` always releases our own lock cleanly in
        # `index_lock.release()`, no concurrent Git process can race on `real_index`, and any drifted target
        # edit committed by `--only` is published atomically via `os.replace` under the same lock.
        real_index = _active_index_path(root)
        index_lock = _IndexLock(real_index)
        index_lock.acquire()
        # Snapshot target entries while holding `<real_index>.lock` so any concurrent staging that landed
        # between `_stage_paths` and `index_lock.acquire()` is never overwritten by post-commit sync.
        locked_entries, _ = _snapshot_index(root, target_list)
        tmp_dir_ctx = tempfile.TemporaryDirectory(prefix="section-commit-idx-", ignore_cleanup_errors=True)
        tmp_index = Path(tmp_dir_ctx.name) / "index"
        if real_index.is_file():
            shutil.copyfile(real_index, tmp_index)
        commit_env = dict(os.environ, GIT_INDEX_FILE=str(tmp_index))
        commit_stderr = _stderr_for_subprocess()
        commit_cmd = ["git", "--literal-pathspecs", "-C", str(root), "commit", "--only", "-F", str(msg_path), "--",
                      *target_list]
        commit_proc = _run_git_commit(commit_cmd, commit_stderr, env=commit_env, landed=landed)
        if commit_proc.returncode == 0:
            mutated = False
    except KeyboardInterrupt:
        landed_out = (commit_proc.stdout if (commit_proc is not None and commit_proc.returncode == 0)
                      else landed.get("out"))
        if landed_out is None and landed.get("ok"):
            landed_out = b"".join(landed.get("chunks", ()))
        if landed_out is not None:
            sha = None
            try:
                sha = _extract_commit_sha(landed_out.decode("utf-8", errors="replace"))
                if index_lock is not None and tmp_dir_ctx is not None:
                    staged_map = _staged_blobs(staged_entries)
                    committed_map = _committed_blobs(root, sha, target_list)
                    drifted = [p for p in target_list if committed_map.get(p) != staged_map.get(p)]
                    to_sync = [p for p in drifted if locked_entries.get(p) == staged_entries.get(p)]
                    if to_sync:
                        sync_index = Path(tmp_dir_ctx.name) / "sync-index"
                        if real_index.is_file():
                            shutil.copyfile(real_index, sync_index)
                        sync_env = dict(os.environ, GIT_INDEX_FILE=str(sync_index))
                        sync = _git(root, "reset", "-q", sha, "--", *to_sync, check=False, env=sync_env)
                        if sync.returncode == 0:
                            index_lock.publish_from(sync_index)
            except (KeyboardInterrupt, Refused, OSError):
                pass
            finally:
                if index_lock is not None:
                    index_lock.release()
                if tmp_dir_ctx is not None:
                    tmp_dir_ctx.cleanup()
            if sha is None:
                raise Refused("commit succeeded, but could not read commit SHA from git output") from None
            sys.stderr.write("section-commit warning: interrupted after commit succeeded\n")
            sys.stdout.write(sha + "\n")
            return 0
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        restored = True
        if mutated:
            try:
                _restore_index(root, target_list, pre_entries, pre_ita)
            except Refused as exc:
                restored = False
                sys.stderr.write(f"section-commit refused: {exc}\n")
        if restored:
            sys.stderr.write("section-commit: interrupted; index restored\n")
        else:
            sys.stderr.write("section-commit: interrupted; index NOT restored\n")
        return 130
    except Refused as orig:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        if mutated:
            try:
                _restore_index(root, target_list, pre_entries, pre_ita)
            except Refused as rb_err:
                raise Refused(f"{orig}; {rb_err}") from None
        raise
    except Exception as exc:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        if mutated:
            try:
                _restore_index(root, target_list, pre_entries, pre_ita)
            except Refused as rb_err:
                raise Refused(f"commit failed unexpectedly: {exc}; {rb_err}") from None
        raise Refused(f"commit failed unexpectedly: {exc}") from None

    if commit_proc.returncode != 0:
        # Release our lock and restore the real index before cleanup or diagnostic forwarding so an interrupt
        # or write error during forwarding can never leave target edits staged after a refused commit.
        if index_lock is not None:
            index_lock.release()
        _restore_index(root, target_list, pre_entries, pre_ita)
        try:
            if tmp_dir_ctx is not None:
                tmp_dir_ctx.cleanup()
            if commit_stderr is subprocess.PIPE:
                _write_stderr_bytes(commit_proc.stderr)
            _write_stderr_bytes(commit_proc.stdout)
        except KeyboardInterrupt:
            sys.stderr.write("section-commit: interrupted; index restored\n")
            return 130
        return commit_proc.returncode

    # Commit already landed: publish only drifted target entries that still match what we staged under our
    # held lock (preserving any concurrent staging that arrived before lock acquisition), always releasing our
    # lock even if SHA extraction fails (e.g. `commit.quiet=true`).
    commit_out = commit_proc.stdout.decode("utf-8", errors="replace")
    sha = None
    try:
        sha = _extract_commit_sha(commit_out)
        staged_map = _staged_blobs(staged_entries)
        committed_map = _committed_blobs(root, sha, target_list)
        drifted = [p for p in target_list if committed_map.get(p) != staged_map.get(p)]
        to_sync = [p for p in drifted if locked_entries.get(p) == staged_entries.get(p)]
        if to_sync:
            sync_index = Path(tmp_dir_ctx.name) / "sync-index"
            if real_index.is_file():
                shutil.copyfile(real_index, sync_index)
            sync_env = dict(os.environ, GIT_INDEX_FILE=str(sync_index))
            sync = _git(root, "reset", "-q", sha, "--", *to_sync, check=False, env=sync_env)
            if sync.returncode == 0:
                index_lock.publish_from(sync_index)
            else:
                index_lock.release()
        else:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        if commit_stderr is subprocess.PIPE:
            _write_stderr_bytes(commit_proc.stderr)
        _write_stderr_bytes(commit_proc.stdout)
    except (KeyboardInterrupt, Refused, OSError):
        if sha is None:
            raise
        sys.stderr.write("section-commit warning: interrupted after commit succeeded\n")
    finally:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
    sys.stdout.write(sha + "\n")
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Commit a TODO section's work whole or not at all, restoring the index on refusal."
    )
    parser.add_argument("--ref", required=True, help="Full section reference, e.g. 'D00 T03 §64'.")
    parser.add_argument("-F", "--file", required=True, help="Path to the commit message file.")
    parser.add_argument("--repo", default=None, help="Repository directory (defaults to git toplevel of cwd).")
    parser.add_argument("paths", nargs="*", help="Paths to include in this commit.")
    return parser.parse_args(argv)


def main(argv=None):
    try:
        args = parse_args(argv)
        return run_commit(args)
    except Refused as exc:
        sys.stderr.write(f"section-commit refused: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
