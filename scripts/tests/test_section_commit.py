# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""scripts/section-commit.py: a section's commit is whole or not made, and a refused one leaves nothing newly staged."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[1]
SCRIPT = ROOT / "scripts" / "section-commit.py"

sys.path.insert(0, str(TESTS))
from test_todo_graph import todo_file


def load_module():
    spec = importlib.util.spec_from_file_location("section_commit_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(shutil.which("git"), "needs git (which runs the hook with its own shell)")
class SectionCommitRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for rel in (
            "scripts/todo-graph.py",
            "scripts/lib/todo_graph.py",
            "scripts/lib/lessons.py",
            "scripts/review-dispatch.py",
            "scripts/hooks/pre-commit",
            "scripts/inventory-report.py",
            "scripts/lib/inventory_claims.py",
            "scripts/lib/inventory_authoring.py",
            "scripts/lib/inventory_layout.py",
            "scripts/lib/word_absences.py",
            "scripts/lib/word_backstage.py",
        ):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, self.root / rel)
        (self.root / "scripts/hooks/pre-commit").chmod(0o755)
        todo = self.root / "todo/00-workspace"
        todo.mkdir(parents=True)
        (todo / "TODO-01-a.md").write_text(
            todo_file([(1, "First", 0, "none", "--"), (2, "Second", 0, "none", "--")]),
            encoding="utf-8",
        )
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        self.sync()
        inv = self.root / "design/inventory/word/ribbon.json"
        inv.parent.mkdir(parents=True, exist_ok=True)
        inv.write_text(json.dumps([{"id": "word.home", "app": "word", "kind": "tab", "label": "Home"}]),
                       encoding="utf-8")
        (self.root / "design/inventory/authoring.json").write_text(json.dumps({"word": "D00 T01 §1"}), encoding="utf-8")
        self.report()
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src/app.txt").write_text("v1\n", encoding="utf-8")
        for args in (
            ["init", "-q"],
            ["config", "user.email", "t@example.com"],
            ["config", "user.name", "T"],
            ["config", "core.autocrlf", "false"],
            ["add", "-A"],
            ["commit", "-qm", "seed"],
            ["config", "core.hooksPath", "scripts/hooks"],
        ):
            self.git(*args)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )

    def sync(self):
        subprocess.run(
            [sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
            check=True,
            capture_output=True,
        )

    def report(self):
        subprocess.run(
            [sys.executable, str(self.root / "scripts/inventory-report.py")],
            check=True,
            capture_output=True,
        )

    def write_msg(self, text):
        path = self.root / ".git" / "commit-msg.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def run_cli(self, ref, msg_path, *paths):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.root), "--ref", ref, "-F", str(msg_path), *paths],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def index_snapshot(self):
        return (
            self.git("ls-files", "--stage").stdout,
            self.git("status", "--porcelain=v1").stdout,
        )

    def head_sha(self):
        return self.git("rev-parse", "HEAD").stdout.strip()

    def test_success_commits_fix_findings_and_triage_and_excludes_other_section(self):
        (self.root / "src/app.txt").write_text("v2-fixed\n", encoding="utf-8")
        findings = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        findings.parent.mkdir(parents=True, exist_ok=True)
        findings.write_text("## Round 1\nfinding text\n", encoding="utf-8")
        triage = self.root / "docs/lessons/triage/00-workspace/D00-T01-s1.md"
        triage.parent.mkdir(parents=True, exist_ok=True)
        triage.write_text("round 1 finding 1: one-off reason\n", encoding="utf-8")
        other = self.root / "docs/reviews/00-workspace/D00-T01-s2.md"
        other.write_text("other section findings\n", encoding="utf-8")
        msg = self.write_msg("fix: apply s1 repair\n\ndetail body\n")

        res = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, f"stdout must hold only short SHA, got: {res.stdout!r}")
        short_sha = lines[0]
        full_sha = self.git("rev-parse", short_sha).stdout.strip()
        self.assertEqual(full_sha, self.head_sha())
        self.assertIn("fix: apply s1 repair", res.stderr)

        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", full_sha).stdout.splitlines())
        self.assertEqual(
            committed,
            {
                "src/app.txt",
                "docs/reviews/00-workspace/D00-T01-s1.md",
                "docs/lessons/triage/00-workspace/D00-T01-s1.md",
            },
        )
        self.assertEqual(self.git("show", f"{full_sha}:src/app.txt").stdout, "v2-fixed\n")
        self.assertEqual(
            self.git("show", f"{full_sha}:docs/reviews/00-workspace/D00-T01-s1.md").stdout,
            "## Round 1\nfinding text\n",
        )
        self.assertEqual(
            self.git("show", f"{full_sha}:docs/lessons/triage/00-workspace/D00-T01-s1.md").stdout,
            "round 1 finding 1: one-off reason\n",
        )
        self.assertEqual(self.git("log", "-1", "--format=%B", full_sha).stdout.strip(),
                         "fix: apply s1 repair\n\ndetail body")
        self.assertTrue(other.exists())
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

    def test_refused_hook_restores_empty_index_and_passes_message_through(self):
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        original_todo = todo_path.read_text(encoding="utf-8")
        modified_todo = original_todo.replace("- [ ] Work.", "- [x] Work.", 1)
        todo_path.write_text(modified_todo, encoding="utf-8")  # plan is now stale; hook will refuse
        findings = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        findings.parent.mkdir(parents=True, exist_ok=True)
        findings.write_text("## Round 1\n", encoding="utf-8")
        msg = self.write_msg("todo: stale plan test\n")

        before_index = self.index_snapshot()
        before_head = self.head_sha()

        res = self.run_cli("D00 T01 §1", msg, "todo/00-workspace/TODO-01-a.md")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout.strip(), "")
        self.assertIn("plan --sync", res.stderr)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertEqual(todo_path.read_text(encoding="utf-8"), modified_todo)

    def test_refused_hook_preserves_preexisting_staged_requested_file(self):
        # Pre-stage src/app.txt cleanly with no extra working-tree edits; also stage stale TODO via helper.
        (self.root / "src/app.txt").write_text("v2-pre-staged\n", encoding="utf-8")
        self.git("add", "src/app.txt")
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        msg = self.write_msg("todo: stale with pre-staged file\n")

        before_index = self.index_snapshot()
        before_head = self.head_sha()

        res = self.run_cli("D00 T01 §1", msg, "src/app.txt", "todo/00-workspace/TODO-01-a.md")
        self.assertEqual(res.returncode, 1)
        self.assertIn("plan --sync", res.stderr)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.splitlines(), ["src/app.txt"])
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v2-pre-staged\n")

    def test_partially_staged_requested_path_is_refused_before_mutation(self):
        app = self.root / "src/app.txt"
        app.write_text("staged-version\n", encoding="utf-8")
        self.git("add", "src/app.txt")
        app.write_text("working-tree-version\n", encoding="utf-8")
        msg = self.write_msg("fix: partial\n")

        before_index = self.index_snapshot()
        before_head = self.head_sha()

        res = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("partially staged", res.stderr)
        self.assertIn("src/app.txt", res.stderr)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "staged-version\n")
        self.assertEqual(app.read_text(encoding="utf-8"), "working-tree-version\n")

    def test_stranger_staged_is_refused_with_exit_2_naming_it(self):
        (self.root / "src/stranger.txt").write_text("stranger\n", encoding="utf-8")
        self.git("add", "src/stranger.txt")
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        msg = self.write_msg("fix: with stranger\n")

        before_index = self.index_snapshot()
        res = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("src/stranger.txt", res.stderr)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_invalid_ref_and_unreadable_message_file_are_refused_exit_2(self):
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        msg = self.write_msg("fix: msg\n")

        bad_ref = self.run_cli("not-a-ref", msg, "src/app.txt")
        self.assertEqual(bad_ref.returncode, 2)
        self.assertIn("invalid --ref", bad_ref.stderr)
        self.assertNotIn("Traceback", bad_ref.stderr)

        missing_msg = self.run_cli("D00 T01 §1", self.root / "missing-msg.txt", "src/app.txt")
        self.assertEqual(missing_msg.returncode, 2)
        self.assertIn("message file not found", missing_msg.stderr)

        empty_msg = self.write_msg("   \n")
        empty_res = self.run_cli("D00 T01 §1", empty_msg, "src/app.txt")
        self.assertEqual(empty_res.returncode, 2)
        self.assertIn("message file is empty", empty_res.stderr)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

    def test_protected_dir_refusal_triggers_only_on_todo_or_inventory_and_includes_ignored(self):
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        self.sync()
        other_review = self.root / "docs/reviews/00-workspace/D00-T01-s2.md"
        other_review.parent.mkdir(parents=True, exist_ok=True)
        other_review.write_text("ignored review\n", encoding="utf-8")
        (self.root / ".git/info/exclude").write_text("docs/reviews/00-workspace/D00-T01-s2.md\n", encoding="utf-8")
        msg = self.write_msg("todo: protected trigger\n")

        # Committing todo/ while an ignored file sits in docs/reviews/ must refuse exit 2 naming the offending file.
        refused = self.run_cli("D00 T01 §1", msg, "todo/00-workspace/TODO-01-a.md", "todo/implementation-plan.md")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("docs/reviews/00-workspace/D00-T01-s2.md", refused.stderr)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

        # Committing a non-protected file while todo/ and docs/reviews/ have unstaged/ignored files must succeed.
        (self.root / "src/app.txt").write_text("v2-code-only\n", encoding="utf-8")
        code_msg = self.write_msg("code: non-protected commit\n")
        ok = self.run_cli("D00 T01 §1", code_msg, "src/app.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(len(ok.stdout.strip().splitlines()), 1)

    def test_failure_after_first_path_staged_rolls_back_and_retry_succeeds(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        (self.root / "src/second.txt").write_text("second\n", encoding="utf-8")
        msg = self.write_msg("fix: retry after staging failure\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        real_git = mod._git

        def fail_second_add(root, *args, **kwargs):
            if len(args) >= 4 and args[0] == "add" and args[-1] == "src/second.txt":
                return subprocess.CompletedProcess(args, 128, b"", b"simulated stage error")
            return real_git(root, *args, **kwargs)

        with mock.patch.object(mod, "_git", side_effect=fail_second_add):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg),
                             "src/app.txt", "src/second.txt"])
        self.assertEqual(code, 2)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

        # Retry without the fault succeeds and commits both files.
        ok = self.run_cli("D00 T01 §1", msg, "src/app.txt", "src/second.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        sha = ok.stdout.strip()
        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", sha).stdout.splitlines())
        self.assertEqual(committed, {"src/app.txt", "src/second.txt"})

    def test_two_commit_plan_remedy_sequence_and_refused_first_commit(self):
        findings = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        findings.parent.mkdir(parents=True, exist_ok=True)
        findings.write_text("## Plan review\n1. **P1** gap\n", encoding="utf-8")

        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        msg1 = self.write_msg("todo: apply plan remedy\n")

        # First attempt with stale plan is refused: stop sequence, no - Planned: line written, HEAD unchanged.
        before_head = self.head_sha()
        refused = self.run_cli("D00 T01 §1", msg1, "todo/00-workspace/TODO-01-a.md")
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertNotIn("- Planned:", findings.read_text(encoding="utf-8"))

        # Sync plan, run commit 1, capture returned SHA, write - Planned:, run commit 2.
        self.sync()
        ok1 = self.run_cli("D00 T01 §1", msg1, "todo/00-workspace/TODO-01-a.md", "todo/implementation-plan.md")
        self.assertEqual(ok1.returncode, 0, ok1.stderr)
        sha1 = ok1.stdout.strip()
        self.assertEqual(self.git("rev-parse", sha1).stdout.strip(), self.head_sha())

        findings.write_text(findings.read_text(encoding="utf-8") + f"\n- Planned: gap 1 in {sha1}\n", encoding="utf-8")
        msg2 = self.write_msg(f"reviews: record plan remedy ({sha1})\n")
        ok2 = self.run_cli("D00 T01 §1", msg2, "docs/reviews/00-workspace/D00-T01-s1.md")
        self.assertEqual(ok2.returncode, 0, ok2.stderr)
        sha2 = ok2.stdout.strip()
        self.assertNotEqual(sha1, sha2)
        self.assertIn(f"- Planned: gap 1 in {sha1}",
                      self.git("show", f"{sha2}:docs/reviews/00-workspace/D00-T01-s1.md").stdout)

    def test_keyboard_interrupt_during_commit_restores_index(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupted\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        real_run = subprocess.run

        def interrupt_commit(cmd, *args, **kwargs):
            if "commit" in cmd:
                raise KeyboardInterrupt()
            return real_run(cmd, *args, **kwargs)

        with mock.patch.object(mod.subprocess, "run", side_effect=interrupt_commit):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_concurrent_stranger_staged_after_staging_does_not_enter_commit_and_sha_comes_from_commit_output(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-isolated\n", encoding="utf-8")
        (self.root / "src/concurrent.txt").write_text("stranger\n", encoding="utf-8")
        msg = self.write_msg("fix: isolated commit\n")

        real_stage = mod._stage_paths

        def stage_then_sneak(root, paths):
            real_stage(root, paths)
            self.git("add", "src/concurrent.txt")

        with mock.patch.object(mod, "_stage_paths", side_effect=stage_then_sneak):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.splitlines())
        self.assertEqual(committed, {"src/app.txt"})
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.splitlines(), ["src/concurrent.txt"])
        # Verify SHA extraction reads the commit output directly rather than HEAD.
        self.assertEqual(mod._extract_commit_sha("[main abc1234] msg\n 1 file changed\n"), "abc1234")
        self.assertEqual(mod._extract_commit_sha("[main abcd] msg\n"), "abcd")

    def test_staged_rename_refuses_when_source_is_omitted(self):
        self.git("mv", "src/app.txt", "src/renamed.txt")
        msg = self.write_msg("fix: destination only\n")
        before_index = self.index_snapshot()
        res = self.run_cli("D00 T01 §1", msg, "src/renamed.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("src/app.txt", res.stderr)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_keyboard_interrupt_with_failed_rollback_never_claims_index_restored(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-interrupt-locked\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt locked\n")
        real_run = subprocess.run
        real_git = mod._git

        def interrupt_commit(cmd, *args, **kwargs):
            if "commit" in cmd:
                raise KeyboardInterrupt()
            return real_run(cmd, *args, **kwargs)

        def fail_restore(root, *args, **kwargs):
            if args and args[0] == "update-index":
                return subprocess.CompletedProcess(args, 128, b"", b"index.lock exists")
            return real_git(root, *args, **kwargs)

        buf = io.StringIO()
        with mock.patch.object(mod.subprocess, "run", side_effect=interrupt_commit), \
                mock.patch.object(mod, "_git", side_effect=fail_restore), \
                mock.patch.object(mod.sys, "stderr", buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        err_text = buf.getvalue()
        self.assertNotIn("index restored", err_text)
        self.assertIn("rollback failed", err_text)
        self.assertIn("index NOT restored", err_text)

    def test_short_four_char_git_abbrev_returns_commit_sha_without_head_lookup(self):
        self.git("config", "core.abbrev", "4")
        (self.root / "src/app.txt").write_text("v2-short-abbrev\n", encoding="utf-8")
        msg = self.write_msg("fix: short abbrev\n")
        res = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(res.returncode, 0, res.stderr)
        sha = res.stdout.strip()
        self.assertGreaterEqual(len(sha), 4)
        self.assertEqual(self.git("rev-parse", sha).stdout.strip(), self.head_sha())

    def test_staging_warnings_and_raw_commit_bytes_are_forwarded_to_stderr(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-warn\n", encoding="utf-8")
        msg = self.write_msg("fix: warnings\n")
        real_git = mod._git
        real_run = subprocess.run
        raw_warning = b"warning: raw-bytes-\xff-stage\n"
        raw_commit_tail = b"\xfe-hook-byte\n"

        def warn_on_add(root, *args, **kwargs):
            done = real_git(root, *args, **kwargs)
            if args and args[0] == "add":
                return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr + raw_warning)
            return done

        def add_raw_commit_bytes(cmd, *args, **kwargs):
            done = real_run(cmd, *args, **kwargs)
            if "commit" in cmd:
                return subprocess.CompletedProcess(done.args, done.returncode, done.stdout + raw_commit_tail, done.stderr)
            return done

        raw_err = io.BytesIO()
        raw_out = io.StringIO()

        class FakeStderr:
            buffer = raw_err

            def write(self, s):
                raw_err.write(s.encode("utf-8"))

            def flush(self):
                pass

        with mock.patch.object(mod, "_git", side_effect=warn_on_add), \
                mock.patch.object(mod.subprocess, "run", side_effect=add_raw_commit_bytes), \
                mock.patch.object(mod.sys, "stderr", FakeStderr()), \
                mock.patch.object(mod.sys, "stdout", raw_out):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        captured_err = raw_err.getvalue()
        self.assertIn(raw_warning, captured_err)
        self.assertIn(raw_commit_tail, captured_err)
        sha = raw_out.getvalue().strip()
        self.assertEqual(self.git("rev-parse", sha).stdout.strip(), self.head_sha())

    def test_wildcard_pathspec_is_treated_literally_and_refused(self):
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        (self.root / "src/other.txt").write_text("other\n", encoding="utf-8")
        msg = self.write_msg("fix: wildcard\n")
        before_index = self.index_snapshot()
        res = self.run_cli("D00 T01 §1", msg, "src/*.txt")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_normalize_path_does_not_dereference_leaf_symlink(self):
        mod = load_module()
        link = self.root / "src/link.txt"
        try:
            link.symlink_to(self.root / "src/app.txt")
        except OSError:
            # Windows without Developer Mode/privilege: verify non-dereferencing via path normalization directly.
            rel, full = mod._normalize_path(self.root, "src/link.txt", base=self.root)
            self.assertEqual(rel, "src/link.txt")
            self.assertEqual(full.name, "link.txt")
            return
        (self.root / "src/app.txt").write_text("target-edited\n", encoding="utf-8")
        msg = self.write_msg("fix: commit symlink only\n")
        res = self.run_cli("D00 T01 §1", msg, "src/link.txt")
        self.assertEqual(res.returncode, 0, res.stderr)
        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.splitlines())
        self.assertEqual(committed, {"src/link.txt"})

    def test_rollback_error_is_reported_and_refused(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        (self.root / "src/second.txt").write_text("second\n", encoding="utf-8")
        msg = self.write_msg("fix: rollback error\n")
        real_git = mod._git

        def fail_second_and_restore(root, *args, **kwargs):
            if len(args) >= 4 and args[0] == "add" and args[-1] == "src/second.txt":
                return subprocess.CompletedProcess(args, 128, b"", b"stage fail")
            if args and args[0] == "update-index":
                return subprocess.CompletedProcess(args, 128, b"", b"index locked")
            return real_git(root, *args, **kwargs)

        err = subprocess.PIPE
        with mock.patch.object(mod, "_git", side_effect=fail_second_and_restore):
            import io
            buf = io.StringIO()
            with mock.patch.object(mod.sys, "stderr", buf):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg),
                                 "src/app.txt", "src/second.txt"])
        self.assertEqual(code, 2)
        self.assertIn("rollback failed", buf.getvalue())
        self.assertIn("index locked", buf.getvalue())
        del err

    def test_already_staged_section_findings_is_included_automatically(self):
        findings = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        findings.parent.mkdir(parents=True, exist_ok=True)
        findings.write_text("## Round 1\nstaged already\n", encoding="utf-8")
        self.git("add", "docs/reviews/00-workspace/D00-T01-s1.md")
        (self.root / "src/app.txt").write_text("v2-with-staged-findings\n", encoding="utf-8")
        msg = self.write_msg("fix: include staged findings\n")

        res = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(res.returncode, 0, res.stderr)
        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.splitlines())
        self.assertEqual(committed, {"src/app.txt", "docs/reviews/00-workspace/D00-T01-s1.md"})

    def test_nonexistent_section_ref_is_refused_exit_2(self):
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        msg = self.write_msg("fix: bad section\n")
        res = self.run_cli("D00 T99 §999999", msg, "src/app.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("section does not exist", res.stderr)

    def test_intent_to_add_flag_is_preserved_on_hook_refusal(self):
        new_file = self.root / "src/ita.txt"
        new_file.write_text("intent content\n", encoding="utf-8")
        self.git("add", "-N", "src/ita.txt")
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        msg = self.write_msg("todo: stale with ita\n")
        before_index = self.index_snapshot()
        self.assertIn(" A src/ita.txt", before_index[1])

        res = self.run_cli("D00 T01 §1", msg, "src/ita.txt", "todo/00-workspace/TODO-01-a.md")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

    def test_non_utf8_message_file_is_refused_exit_2_without_traceback(self):
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        bad_msg = self.root / ".git" / "utf16-msg.txt"
        bad_msg.write_bytes("fix: utf16\n".encode("utf-16"))
        res = self.run_cli("D00 T01 §1", bad_msg, "src/app.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("UTF-8", res.stderr)
        self.assertNotIn("Traceback", res.stderr)


def _section_slice(text, heading):
    start = text.index(heading)
    rest = text[start + len(heading):]
    next_h = rest.find("\n### ")
    return heading + (rest if next_h == -1 else rest[:next_h])


class SkillInstructions(unittest.TestCase):
    def test_all_four_skill_files_require_section_commit_and_returned_sha(self):
        process_files = (
            ROOT / ".claude/skills/process-todo-section/SKILL.md",
            ROOT / ".agents/skills/process-todo-section/SKILL.md",
        )
        review_files = (
            ROOT / ".claude/skills/review-todo-section/SKILL.md",
            ROOT / ".agents/skills/review-todo-section/SKILL.md",
        )
        for path in process_files:
            text = path.read_text(encoding="utf-8")
            step3a = _section_slice(text, "### 3a. Plan review")
            step7 = _section_slice(text, "### 7. Commit")
            for block in (step3a, step7):
                self.assertIn("python scripts/section-commit.py", block, str(path))
                self.assertIn("one commit to a command", block, str(path))
                self.assertIn("stop", block.lower(), str(path))
                self.assertIn("non-zero", block.lower(), str(path))
            self.assertIn("- Planned:", step3a, str(path))
            self.assertIn("never read `HEAD` afterwards", step3a, str(path))
            self.assertIn("never from `HEAD` read afterwards", step7, str(path))
            self.assertNotIn("run `git commit`", step7.lower(), str(path))
        for path in review_files:
            text = path.read_text(encoding="utf-8")
            step3 = _section_slice(text, "### 3. Review passes")
            step4 = _section_slice(text, "### 4. Re-run the gates")
            self.assertIn("python scripts/section-commit.py", step3, str(path))
            self.assertIn("one commit to a command", step3, str(path))
            self.assertIn("non-zero", step3.lower(), str(path))
            self.assertIn("stop immediately before", step3.lower(), str(path))
            self.assertIn("- Implemented:", step3, str(path))
            self.assertIn("never `HEAD` read afterwards", step3, str(path))
            self.assertIn("python scripts/section-commit.py", step4, str(path))
            self.assertNotIn("run `git commit`", step3.lower(), str(path))
            self.assertNotIn("run `git commit`", step4.lower(), str(path))


if __name__ == "__main__":
    unittest.main()
