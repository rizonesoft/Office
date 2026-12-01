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
import errno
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
import uuid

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
        self._written = False
        self._replace_attempted = False
        self._replace_failed = False

    def acquire(self):
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
            self.fd = os.open(str(self.lock_path), flags, 0o666)
        except FileExistsError:
            raise Refused(f"git index is locked ({self.lock_path}); another git process may be running") from None
        try:
            st = os.fstat(self.fd)
            self.lock_id = (st.st_dev, st.st_ino)
        except BaseException:
            self.release()
            raise

    def _still_owns_lock(self):
        if self.published or self.lock_id is None:
            return False
        try:
            cur_st = os.stat(self.lock_path)
            return (cur_st.st_dev, cur_st.st_ino) == self.lock_id
        except OSError:
            return False

    def publish_from(self, updated_index_path):
        """Atomically publish `updated_index_path` over `self.real_index`, surviving a single Ctrl+C before
        `os.replace` (including during `os.write`) and retrying transient `os.replace` sharing violations
        briefly. Writes only through `self.fd` and never reopens `lock_path` by pathname after `self.fd`
        closes, so a successor's lock can never be overwritten even if `os.stat` fails. Returns True if a
        `KeyboardInterrupt` arrived during publication."""
        if updated_index_path is None:
            return False
        interrupted = False
        for _attempt in range(2):
            try:
                if not self._written:
                    if not updated_index_path.is_file():
                        return interrupted
                    data = updated_index_path.read_bytes()
                    if self.fd is None:
                        return interrupted
                    # Write directly via `self.fd` so a `KeyboardInterrupt` mid-write keeps `self.fd` open
                    # for the retry to rewind, rewrite from byte 0, close, and publish atomically.
                    os.lseek(self.fd, 0, os.SEEK_SET)
                    os.ftruncate(self.fd, 0)
                    view = memoryview(data)
                    written = 0
                    while written < len(data):
                        n = os.write(self.fd, view[written:])
                        if n <= 0:
                            raise OSError("short write to index lock")
                        written += n
                    # Mark `_written = True` once all bytes are written, then close `self.fd` outside the
                    # write branch so a single Ctrl+C either before or after `os.close(fd)` still closes
                    # the descriptor (treating already-closed EBADF on retry as closed) and finishes `os.replace`.
                    self._written = True
                if self.fd is not None:
                    fd = self.fd
                    try:
                        os.close(fd)
                    except OSError as exc:
                        if exc.errno != errno.EBADF:
                            raise
                    self.fd = None
                elif self._replace_attempted and not self._still_owns_lock():
                    return interrupted
                last_err = None
                for retry in range(10):
                    self._replace_attempted = True
                    self._replace_failed = False
                    try:
                        os.replace(self.lock_path, self.real_index)
                        self.published = True
                        return interrupted
                    except OSError as exc:
                        self._replace_failed = True
                        last_err = exc
                        if retry < 9:
                            time.sleep(0.05)
                raise last_err
            except KeyboardInterrupt:
                interrupted = True
                if self._replace_attempted and not self._still_owns_lock():
                    return interrupted
        return interrupted

    def release(self):
        acquired = (self.fd is not None) or (self.lock_id is not None)
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
            finally:
                self.fd = None
        if acquired and not self.published:
            try:
                if self.lock_id is None or not self._replace_attempted or self._replace_failed:
                    # `os.replace` either never ran or failed with OSError, so `lock_path` is still our own
                    # exclusive lock and can be unlinked directly even if `os.stat` is denied.
                    self.lock_path.unlink(missing_ok=True)
                else:
                    cur_st = os.stat(self.lock_path)
                    if (cur_st.st_dev, cur_st.st_ino) == self.lock_id:
                        self.lock_path.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
            except OSError as exc:
                sys.stderr.write(f"section-commit warning: could not remove index lock {self.lock_path}: {exc}\n")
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


def _stage_paths(root, paths, env=None):
    """Stage paths one by one into the active index (or `env['GIT_INDEX_FILE']`)."""
    for path in paths:
        done = _git(root, "add", "-A", "--", path, check=False, env=env)
        _write_stderr_bytes(done.stdout)
        _write_stderr_bytes(done.stderr)
        if done.returncode != 0:
            msg = done.stderr.decode("utf-8", errors="replace").strip()
            raise Refused(f"failed to stage {path}: {msg}")


def _short_oid(root, oid):
    done = _git(root, "rev-parse", "--short", oid, check=False)
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", errors="replace").strip() or None


def _commit_landed_before_interrupt(root, reflog_action):
    """Find our exact commit OID from Git's HEAD reflog via our per-invocation `GIT_REFLOG_ACTION` token,
    completely independent of commit message text, `commit-msg` hook rewrites, multiline subjects, or concurrent
    invocations committing the same files and subject."""
    if not reflog_action:
        return None, None
    done = _git(root, "reflog", "HEAD", "--format=%H%x00%gs", check=False)
    if done.returncode != 0:
        return None, None
    prefix = reflog_action + ":"
    # Iterate oldest-to-newest so if a `post-commit` hook inherits `GIT_REFLOG_ACTION` and creates a follow-up
    # commit before stalling, we return our original section commit (the first matching entry), never the hook's
    # follow-up commit.
    for line in reversed(done.stdout.decode("utf-8", errors="replace").splitlines()):
        oid, sep, summary = line.partition("\x00")
        if sep and oid and (summary == reflog_action or summary.startswith(prefix)):
            return oid, _short_oid(root, oid) or oid
    return None, None


def _build_hook_shim_dir(root, tmp_dir):
    """Wrap active repository hooks in a temporary directory that strips `GIT_REFLOG_ACTION` before exec'ing
    the real hook, so no `pre-commit` or `post-commit` hook child can inherit our per-invocation reflog token."""
    done = _git(root, "rev-parse", "--git-path", "hooks", check=False)
    if done.returncode != 0:
        return None
    raw_bytes = done.stdout
    if os.name == "nt" and raw_bytes.endswith(b"\r\n"):
        raw_bytes = raw_bytes[:-2]
    elif raw_bytes.endswith(b"\n"):
        raw_bytes = raw_bytes[:-1]
    if not raw_bytes:
        return None
    hooks_dir = Path(os.fsdecode(raw_bytes))
    if not hooks_dir.is_absolute():
        hooks_dir = root / hooks_dir
    if not hooks_dir.is_dir():
        return None
    active = []
    for entry in sorted(hooks_dir.iterdir()):
        if entry.name.endswith(".sample") or not entry.is_file():
            continue
        if os.name != "nt" and not os.access(entry, os.X_OK):
            continue
        active.append(entry)
    if not active:
        return None
    shim_dir = tmp_dir / "hooks"
    shim_dir.mkdir(parents=True, exist_ok=True)
    for entry in active:
        # Preserve the leaf symlink name (do not call .resolve()) so symlinked dispatchers see their hook name in $0.
        abs_entry = Path(os.path.abspath(entry))
        target_bytes = abs_entry.as_posix().encode("utf-8") if os.name == "nt" else os.fsencode(abs_entry)
        quoted = b"'" + target_bytes.replace(b"'", b"'\"'\"'") + b"'"
        shim = shim_dir / entry.name
        shim.write_bytes(b"#!/bin/sh\nunset GIT_REFLOG_ACTION\nexec " + quoted + b' "$@"\n')
        if os.name != "nt":
            os.chmod(shim, 0o700)
    return shim_dir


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

    # Hold `<real_index>.lock` in the parent process BEFORE reading staged state or staging, and stage/commit
    # exclusively against a private temporary copy of `real_index`:
    # - A pre-existing foreign lock is refused before any index read or write occurs.
    # - No concurrent Git writer can race between `already_staged`/`partially_staged` checks, staging, commit,
    #   and publication.
    # - Any failure (preflight refusal, staging error, hook refusal, interrupt, forced tree kill) leaves
    #   `real_index` completely untouched once `index_lock.release()` runs.
    # - On commit success (normal or landed-interrupt), `tmp_index` already reflects the exact committed blobs
    #   (including any working-tree drift) alongside all untouched non-target entries, and publishes atomically
    #   via `os.replace` under our held lock.
    real_index = _active_index_path(root)
    tmp_dir_ctx = None
    tmp_index = None
    index_lock = None
    commit_proc = None
    reflog_action = f"commit (section-commit-{uuid.uuid4().hex})"
    commit_started = False
    target_list = []
    landed = {}
    try:
        index_lock = _IndexLock(real_index)
        index_lock.acquire()

        # Disable rename detection so both the deleted source and added destination appear separately.
        already_staged = set(_git_paths(root, "diff", "--cached", "--no-renames", "--name-only", "-z"))

        target_list = list(requested)
        target_set = set(target_list)
        for rec in (findings_rel, triage_rel):
            if rec not in target_set and (rec in already_staged or _has_working_changes(root, rec)):
                target_list.append(rec)
                target_set.add(rec)

        if not target_list:
            raise Refused(
                "nothing to commit: pass at least one path or have changes in the section's findings or triage file"
            )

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

        tmp_dir_ctx = tempfile.TemporaryDirectory(prefix="section-commit-idx-", ignore_cleanup_errors=True)
        tmp_dir = Path(tmp_dir_ctx.name)
        tmp_index = tmp_dir / "index"
        if real_index.is_file():
            # Preserve real_index's mtime so Git's racy-git check still re-hashes same-size same-tick edits.
            shutil.copy2(real_index, tmp_index)
        stage_env = dict(os.environ, GIT_INDEX_FILE=str(tmp_index))
        stage_env.pop("GIT_REFLOG_ACTION", None)
        _stage_paths(root, target_list, env=stage_env)
        shim_hooks_dir = _build_hook_shim_dir(root, tmp_dir)
        commit_env = dict(stage_env, GIT_REFLOG_ACTION=reflog_action)
        commit_started = True
        commit_stderr = _stderr_for_subprocess()
        commit_cmd = ["git", "--literal-pathspecs", "-C", str(root), "-c", "core.logAllRefUpdates=true"]
        if shim_hooks_dir is not None:
            hooks_arg = shim_hooks_dir.as_posix() if os.name == "nt" else str(shim_hooks_dir)
            commit_cmd.extend(["-c", f"core.hooksPath={hooks_arg}"])
        commit_cmd.extend(["commit", "--only", "-F", str(msg_path), "--", *target_list])
        commit_proc = _run_git_commit(commit_cmd, commit_stderr, env=commit_env, landed=landed)
    except KeyboardInterrupt:
        try:
            landed_out = (commit_proc.stdout if (commit_proc is not None and commit_proc.returncode == 0)
                          else landed.get("out"))
            if landed_out is None and landed.get("ok"):
                landed_out = b"".join(landed.get("chunks", ()))
            landed_oid, landed_sha = (None, None)
            if landed_out is None and commit_started and target_list:
                landed_oid, landed_sha = _commit_landed_before_interrupt(root, reflog_action)
            if landed_out is not None or landed_sha is not None:
                sha = landed_sha
                pub_err = None
                try:
                    if index_lock is not None:
                        if landed_oid is not None and tmp_dir_ctx is not None:
                            # Sync our targets plus both sides of any rename/edit in landed_oid..HEAD onto a
                            # fresh copy of `real_index` so neither our edit nor an intervening commit is left
                            # inverted in `real_index`.
                            sync_index = Path(tmp_dir_ctx.name) / "post-commit-sync-index"
                            if real_index.is_file():
                                shutil.copyfile(real_index, sync_index)
                            intervening = _git_paths(
                                root, "diff", "--no-renames", "--name-only", "-z", landed_oid, "HEAD"
                            )
                            sync_paths = sorted(set(target_list) | set(intervening))
                            sync_env = dict(os.environ, GIT_INDEX_FILE=str(sync_index))
                            sync = _git(root, "reset", "-q", "HEAD", "--", *sync_paths, check=False, env=sync_env)
                            if sync.returncode != 0:
                                raise OSError(sync.stderr.decode("utf-8", errors="replace").strip() or "git reset failed")
                            index_lock.publish_from(sync_index)
                        else:
                            index_lock.publish_from(tmp_index)
                    if sha is None:
                        sha = _extract_commit_sha(landed_out.decode("utf-8", errors="replace"))
                except OSError as exc:
                    pub_err = exc
                    if sha is None and landed_out is not None:
                        try:
                            sha = _extract_commit_sha(landed_out.decode("utf-8", errors="replace"))
                        except Refused:
                            pass
                except (KeyboardInterrupt, Refused):
                    pass
                if pub_err is not None:
                    raise Refused(
                        f"commit {sha or '(unknown)'} landed, but updating git index failed: {pub_err}"
                    ) from None
                if sha is None:
                    raise Refused("commit succeeded, but could not read commit SHA from git output") from None
                sys.stderr.write("section-commit warning: interrupted after commit succeeded\n")
                sys.stdout.write(sha + "\n")
                return 0
            sys.stderr.write("section-commit: interrupted; index restored\n")
            return 130
        finally:
            if index_lock is not None:
                index_lock.release()
            if tmp_dir_ctx is not None:
                tmp_dir_ctx.cleanup()
    except Refused:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        raise
    except Exception as exc:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        raise Refused(f"commit failed unexpectedly: {exc}") from None

    if commit_proc.returncode != 0:
        # Release our lock and discard `tmp_index` before diagnostic forwarding; `real_index` was never mutated.
        if index_lock is not None:
            index_lock.release()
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

    # Commit already landed: publish `tmp_index` BEFORE extracting SHA so an unreadable commit summary (e.g.
    # `commit.quiet=true`) never leaves stale entries in `real_index`, and surface any persistent `OSError`
    # during publication instead of silently discarding it.
    commit_out = commit_proc.stdout.decode("utf-8", errors="replace")
    sha = None
    interrupted = False
    try:
        try:
            interrupted = index_lock.publish_from(tmp_index)
        except OSError as exc:
            try:
                sha = _extract_commit_sha(commit_out)
            except Refused:
                pass
            raise Refused(f"commit {sha or '(unknown)'} landed, but updating git index failed: {exc}") from None
        sha = _extract_commit_sha(commit_out)
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
        if commit_stderr is subprocess.PIPE:
            _write_stderr_bytes(commit_proc.stderr)
        _write_stderr_bytes(commit_proc.stdout)
    except KeyboardInterrupt:
        interrupted = True
        if index_lock is not None and not index_lock.published:
            try:
                index_lock.publish_from(tmp_index)
            except OSError as exc:
                if sha is None:
                    try:
                        sha = _extract_commit_sha(commit_out)
                    except Refused:
                        pass
                raise Refused(f"commit {sha or '(unknown)'} landed, but updating git index failed: {exc}") from None
        if sha is None:
            try:
                sha = _extract_commit_sha(commit_out)
            except Refused:
                raise
    finally:
        if index_lock is not None:
            index_lock.release()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()
    if interrupted:
        sys.stderr.write("section-commit warning: interrupted after commit succeeded\n")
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
