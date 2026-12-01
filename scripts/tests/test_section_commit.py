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

    def test_same_size_same_tick_edit_is_staged_under_racy_git(self):
        # CI failure on cff5f1e (run 46673837127): copying the real index with copyfile() gave tmp_index a newer
        # mtime, defeating Git's racy-git check so a same-size edit with the same mtime as the index was skipped.
        import os
        import time

        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        real_index = self.root / ".git/index"
        st = os.stat(todo_path)
        time.sleep(0.05)
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        os.utime(todo_path, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.utime(real_index, ns=(st.st_atime_ns, st.st_mtime_ns))

        findings = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        findings.parent.mkdir(parents=True, exist_ok=True)
        findings.write_text("## Plan review\n1. **P1** gap\n", encoding="utf-8")
        msg = self.write_msg("todo: racy-git stale plan must still be refused\n")
        refused = self.run_cli("D00 T01 §1", msg, "todo/00-workspace/TODO-01-a.md")
        self.assertNotEqual(refused.returncode, 0, refused.stdout + refused.stderr)

    def test_keyboard_interrupt_during_commit_restores_index(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupted\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        def interrupt_commit(cmd, commit_stderr, **kwargs):
            raise KeyboardInterrupt()

        with mock.patch.object(mod, "_run_git_commit", side_effect=interrupt_commit):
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
        sneak_res = {}

        def stage_then_sneak(root, paths, env=None):
            real_stage(root, paths, env=env)
            sneak_res["done"] = subprocess.run(
                ["git", "-C", str(self.root), "add", "src/concurrent.txt"],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )

        with mock.patch.object(mod, "_stage_paths", side_effect=stage_then_sneak):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertNotEqual(sneak_res["done"].returncode, 0)
        self.assertIn("index.lock", sneak_res["done"].stderr)
        committed = set(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.splitlines())
        self.assertEqual(committed, {"src/app.txt"})
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.splitlines(), [])
        # Verify SHA extraction reads the commit output directly rather than HEAD.
        self.assertEqual(mod._extract_commit_sha("[main abc1234] msg\n 1 file changed\n"), "abc1234")
        self.assertEqual(mod._extract_commit_sha("[main abcd] msg\n"), "abcd")

    def test_file_edited_between_staging_and_commit_leaves_clean_staged_diff(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-staged\n", encoding="utf-8")
        msg = self.write_msg("fix: edited between stage and commit\n")
        real_stage = mod._stage_paths

        def stage_then_edit(root, paths, env=None):
            real_stage(root, paths, env=env)
            (self.root / "src/app.txt").write_text("v3-edited-before-commit\n", encoding="utf-8")

        with mock.patch.object(mod, "_stage_paths", side_effect=stage_then_edit):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v3-edited-before-commit\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertEqual(self.git("diff", "--name-only").stdout.strip(), "")

    def test_concurrent_unrelated_commit_before_git_commit_survives_in_head(self):
        import os
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-app\n", encoding="utf-8")
        msg = self.write_msg("fix: app beside concurrent commit\n")
        real_commit = mod._run_git_commit

        def commit_after_competing_commit(cmd, commit_stderr, **kwargs):
            # Another client (e.g. a sibling worktree) commits an unrelated file before `git commit --only` starts.
            other = self.root / "src/other.txt"
            other.write_text("concurrent-other\n", encoding="utf-8")
            alt_idx = self.root / ".git" / "other-worktree-index"
            shutil.copyfile(self.root / ".git" / "index", alt_idx)
            env = dict(os.environ, GIT_INDEX_FILE=str(alt_idx))
            try:
                subprocess.run(["git", "-C", str(self.root), "add", "src/other.txt"], check=True, env=env)
                subprocess.run(["git", "-C", str(self.root), "commit", "-q", "--only", "-m", "concurrent: add other",
                                "--", "src/other.txt"], check=True, env=env)
            finally:
                alt_idx.unlink(missing_ok=True)
            return real_commit(cmd, commit_stderr, **kwargs)

        with mock.patch.object(mod, "_run_git_commit", side_effect=commit_after_competing_commit):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v2-app\n")
        self.assertEqual(self.git("show", "HEAD:src/other.txt").stdout, "concurrent-other\n")

    def test_interrupt_during_refusal_forwarding_still_restores_index(self):
        import io
        mod = load_module()
        hook = self.root / "scripts/hooks/pre-commit"
        hook.write_text("#!/bin/sh\necho refused >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        (self.root / "src/app.txt").write_text("v2-refused-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: refused then interrupted\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()
        real_commit = mod._run_git_commit
        real_write = mod._write_stderr_bytes
        refused = {"done": False}

        def run_then_mark(cmd, commit_stderr, **kwargs):
            done = real_commit(cmd, commit_stderr, **kwargs)
            refused["done"] = True
            return done

        def interrupt_refusal_write(data):
            if refused["done"]:
                raise KeyboardInterrupt()
            return real_write(data)

        err_buf = io.StringIO()
        with mock.patch.object(mod, "_run_git_commit", side_effect=run_then_mark), \
                mock.patch.object(mod, "_write_stderr_bytes", side_effect=interrupt_refusal_write), \
                mock.patch.object(mod.sys, "stderr", err_buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_interrupt_inside_tree_end_after_git_commit_zero_still_emits_sha(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-tree-end-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt in tree.end after exit 0\n")
        before_head = self.head_sha()
        orig_end = mod.process_tree.Tree.end
        fired = {"done": False}

        def interrupt_first_end(self_t):
            if not fired["done"]:
                fired["done"] = True
                raise KeyboardInterrupt()
            return orig_end(self_t)

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with mock.patch.object(mod.process_tree.Tree, "end", interrupt_first_end), \
                mock.patch.object(mod.sys, "stdout", out_buf), \
                mock.patch.object(mod.sys, "stderr", err_buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(fired["done"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)

    def test_interrupt_inside_tree_exit_after_git_commit_zero_still_emits_sha(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-tree-exit-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt in tree.__exit__ after exit 0\n")
        before_head = self.head_sha()
        orig_exit = mod.process_tree.Tree.__exit__
        fired = {"done": False}

        def interrupt_first_exit(self_t, *a):
            if not fired["done"]:
                fired["done"] = True
                raise KeyboardInterrupt()
            return orig_exit(self_t, *a)

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with mock.patch.object(mod.process_tree.Tree, "__exit__", interrupt_first_exit), \
                mock.patch.object(mod.sys, "stdout", out_buf), \
                mock.patch.object(mod.sys, "stderr", err_buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(fired["done"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)

    def test_drifted_sync_respects_concurrent_index_lock_without_unlinking_it(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-staged\n", encoding="utf-8")
        msg = self.write_msg("fix: index lock protocol checks\n")
        real_stage = mod._stage_paths
        lock_file = self.root / ".git" / "index.lock"

        # 1. Pre-existing foreign lock: refused (exit 2) before any index write, foreign lock untouched, index unchanged.
        before_index_1 = self.index_snapshot()
        lock_file.write_bytes(b"other-git-client-lock")
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        try:
            with mock.patch.object(mod.sys, "stdout", out_buf), \
                    mock.patch.object(mod.sys, "stderr", err_buf):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            self.assertEqual(code, 2)
            self.assertTrue(lock_file.is_file(), "foreign lock must never be unlinked")
            self.assertEqual(lock_file.read_bytes(), b"other-git-client-lock")
            self.assertEqual(self.index_snapshot(), before_index_1, "refused foreign lock must leave nothing staged")
        finally:
            lock_file.unlink(missing_ok=True)

        # 2. Target drifts between staging and commit AND Ctrl+C hits the landed-interrupt handler:
        # `tmp_index` is published under our held lock so real index matches the committed v4-worktree cleanly.
        (self.root / "src/app.txt").write_text("v3-staged\n", encoding="utf-8")
        orig_end = mod.process_tree.Tree.end
        drift_fired = {"done": False}

        def stage_then_drift_v4(root, paths, env=None):
            real_stage(root, paths, env=env)
            (self.root / "src/app.txt").write_text("v4-worktree\n", encoding="utf-8")

        def interrupt_on_first_end(self_t):
            if not drift_fired["done"]:
                drift_fired["done"] = True
                raise KeyboardInterrupt()
            return orig_end(self_t)

        out_buf_drift = io.StringIO()
        err_buf_drift = io.StringIO()
        with mock.patch.object(mod, "_stage_paths", side_effect=stage_then_drift_v4), \
                mock.patch.object(mod.process_tree.Tree, "end", interrupt_on_first_end), \
                mock.patch.object(mod.sys, "stdout", out_buf_drift), \
                mock.patch.object(mod.sys, "stderr", err_buf_drift):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertTrue(drift_fired["done"])
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v4-worktree\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v4-worktree\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertFalse(lock_file.exists())

        # 3. Unreadable commit summary (SHA extraction failure) still publishes tmp_index and releases our parent lock.
        (self.root / "src/app.txt").write_text("v5-quiet\n", encoding="utf-8")
        out_buf_q = io.StringIO()
        err_buf_q = io.StringIO()
        with mock.patch.object(mod, "_extract_commit_sha", side_effect=mod.Refused("unreadable summary")), \
                mock.patch.object(mod.sys, "stdout", out_buf_q), \
                mock.patch.object(mod.sys, "stderr", err_buf_q):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 2)
        self.assertFalse(lock_file.exists(), "SHA extraction failure must not strand parent index lock")
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5-quiet\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5-quiet\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

        # 3b. Single Ctrl+C during publish_from (at is_file() BEFORE read_bytes/os.replace) still finishes atomic
        # publication cleanly.
        (self.root / "src/app.txt").write_text("v5b-kb-before-replace\n", encoding="utf-8")
        orig_is_file = mod.Path.is_file
        kb_fired = {"done": False}

        def kb_once_on_tmp_is_file(self_p):
            if not kb_fired["done"] and self_p.name == "index" and "section-commit-idx-" in str(self_p.parent):
                kb_fired["done"] = True
                raise KeyboardInterrupt()
            return orig_is_file(self_p)

        out_buf_kb = io.StringIO()
        err_buf_kb = io.StringIO()
        with mock.patch.object(mod.Path, "is_file", kb_once_on_tmp_is_file), \
                mock.patch.object(mod.sys, "stdout", out_buf_kb), \
                mock.patch.object(mod.sys, "stderr", err_buf_kb):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(kb_fired["done"])
        self.assertEqual(code, 0)
        self.assertFalse(lock_file.exists())
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5b-kb-before-replace\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5b-kb-before-replace\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertIn("interrupted after commit succeeded", err_buf_kb.getvalue())

        # 3b-2. Single Ctrl+C during os.write inside publish_from keeps self.fd open so retry finishes atomic
        # publication cleanly.
        (self.root / "src/app.txt").write_text("v5b2-kb-during-write\n", encoding="utf-8")
        orig_os_write = mod.os.write
        kb_write_fired = {"done": False}

        def kb_once_on_write(fd, data):
            if not kb_write_fired["done"]:
                kb_write_fired["done"] = True
                raise KeyboardInterrupt()
            return orig_os_write(fd, data)

        out_buf_kbw = io.StringIO()
        err_buf_kbw = io.StringIO()
        with mock.patch.object(mod.os, "write", side_effect=kb_once_on_write), \
                mock.patch.object(mod.sys, "stdout", out_buf_kbw), \
                mock.patch.object(mod.sys, "stderr", err_buf_kbw):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(kb_write_fired["done"])
        self.assertEqual(code, 0)
        self.assertFalse(lock_file.exists())
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5b2-kb-during-write\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5b2-kb-during-write\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertIn("interrupted after commit succeeded", err_buf_kbw.getvalue())

        # 3b-3. Single Ctrl+C as os.close(fd) returns after writing still proceeds to os.replace on retry.
        (self.root / "src/app.txt").write_text("v5b3-kb-after-close\n", encoding="utf-8")
        orig_os_close = mod.os.close
        kb_close_fired = {"done": False}
        tracked_fd = {"fd": None}
        orig_acquire_3b3 = mod._IndexLock.acquire

        def track_fd_acquire(self_lock):
            orig_acquire_3b3(self_lock)
            tracked_fd["fd"] = self_lock.fd

        def kb_once_after_close(fd):
            orig_os_close(fd)
            if not kb_close_fired["done"] and fd == tracked_fd["fd"]:
                kb_close_fired["done"] = True
                raise KeyboardInterrupt()

        out_buf_kbc = io.StringIO()
        err_buf_kbc = io.StringIO()
        with mock.patch.object(mod._IndexLock, "acquire", track_fd_acquire), \
                mock.patch.object(mod.os, "close", side_effect=kb_once_after_close), \
                mock.patch.object(mod.sys, "stdout", out_buf_kbc), \
                mock.patch.object(mod.sys, "stderr", err_buf_kbc):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(kb_close_fired["done"])
        self.assertEqual(code, 0)
        self.assertFalse(lock_file.exists())
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5b3-kb-after-close\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5b3-kb-after-close\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertIn("interrupted after commit succeeded", err_buf_kbc.getvalue())

        # 3b-4. Single Ctrl+C BEFORE os.close(fd) executes still closes self.fd on retry, publishes atomically,
        # and leaves subsequent git writes clean.
        (self.root / "src/app.txt").write_text("v5b4-kb-before-close\n", encoding="utf-8")
        kb_before_close_fired = {"done": False}
        tracked_fd_4 = {"fd": None}

        def track_fd_acquire_4(self_lock):
            orig_acquire_3b3(self_lock)
            tracked_fd_4["fd"] = self_lock.fd

        def kb_once_before_close(fd):
            if not kb_before_close_fired["done"] and fd == tracked_fd_4["fd"]:
                kb_before_close_fired["done"] = True
                raise KeyboardInterrupt()
            return orig_os_close(fd)

        out_buf_kbc4 = io.StringIO()
        err_buf_kbc4 = io.StringIO()
        with mock.patch.object(mod._IndexLock, "acquire", track_fd_acquire_4), \
                mock.patch.object(mod.os, "close", side_effect=kb_once_before_close), \
                mock.patch.object(mod.sys, "stdout", out_buf_kbc4), \
                mock.patch.object(mod.sys, "stderr", err_buf_kbc4):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(kb_before_close_fired["done"])
        self.assertEqual(code, 0)
        self.assertFalse(lock_file.exists())
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5b4-kb-before-close\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5b4-kb-before-close\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertIn("interrupted after commit succeeded", err_buf_kbc4.getvalue())
        # Follow-up git write succeeds with no stale lock or held descriptor.
        (self.root / "src/app.txt").write_text("v5b4-followup\n", encoding="utf-8")
        self.git("add", "src/app.txt")
        self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 3b-5. Single Ctrl+C as os.close(fd) returns WHILE os.stat on the lock raises PermissionError:
        # because replacement has never started, retry still proceeds to os.replace and publishes cleanly.
        (self.root / "src/app.txt").write_text("v5b5-kb-close-stat-denied\n", encoding="utf-8")
        kb_close_5_fired = {"done": False}
        stat_block_5 = {"on": False}
        tracked_fd_5 = {"fd": None}
        orig_stat_5 = mod.os.stat

        def track_fd_acquire_5(self_lock):
            orig_acquire_3b3(self_lock)
            tracked_fd_5["fd"] = self_lock.fd

        def kb_after_close_block_stat(fd):
            orig_os_close(fd)
            if not kb_close_5_fired["done"] and fd == tracked_fd_5["fd"]:
                kb_close_5_fired["done"] = True
                stat_block_5["on"] = True
                raise KeyboardInterrupt()

        def stat_denied_5(path, *a, **kw):
            if stat_block_5["on"] and str(path).endswith(".lock"):
                raise PermissionError("lock stat denied")
            return orig_stat_5(path, *a, **kw)

        out_buf_kbc5 = io.StringIO()
        err_buf_kbc5 = io.StringIO()
        with mock.patch.object(mod._IndexLock, "acquire", track_fd_acquire_5), \
                mock.patch.object(mod.os, "close", side_effect=kb_after_close_block_stat), \
                mock.patch.object(mod.os, "stat", side_effect=stat_denied_5), \
                mock.patch.object(mod.sys, "stdout", out_buf_kbc5), \
                mock.patch.object(mod.sys, "stderr", err_buf_kbc5):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        stat_block_5["on"] = False
        self.assertTrue(kb_close_5_fired["done"])
        self.assertEqual(code, 0)
        self.assertFalse(lock_file.exists())
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v5b5-kb-close-stat-denied\n")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5b5-kb-close-stat-denied\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertIn("interrupted after commit succeeded", err_buf_kbc5.getvalue())

        # 3c. Persistent OSError on os.replace refuses exit 2 naming the actual landed SHA and error, and releases
        # our own lock cleanly when stat succeeds.
        (self.root / "src/app.txt").write_text("v5c-oserror\n", encoding="utf-8")
        out_buf_os = io.StringIO()
        err_buf_os = io.StringIO()
        try:
            with mock.patch.object(mod.os, "replace", side_effect=PermissionError("sharing violation")), \
                    mock.patch.object(mod.time, "sleep", return_value=None), \
                    mock.patch.object(mod.sys, "stdout", out_buf_os), \
                    mock.patch.object(mod.sys, "stderr", err_buf_os):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            landed_head_c = self.head_sha()
            self.assertEqual(code, 2)
            self.assertFalse(lock_file.exists(), "publish OSError must release parent index lock when readable")
            self.assertIn(landed_head_c[:7], err_buf_os.getvalue())
            self.assertNotIn("(unknown)", err_buf_os.getvalue())
            self.assertIn("sharing violation", err_buf_os.getvalue())
            self.assertIn("updating git index failed", err_buf_os.getvalue())
            self.assertEqual(out_buf_os.getvalue().strip(), "")
        finally:
            self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 3c-2. When both os.replace and os.stat raise PermissionError, never mark published; refuse exit 2 with
        # the landed SHA AND unlink our own failed-replace lock directly without needing os.stat.
        (self.root / "src/app.txt").write_text("v5c2-stat-denied\n", encoding="utf-8")
        out_buf_os2 = io.StringIO()
        err_buf_os2 = io.StringIO()
        orig_stat = mod.os.stat
        stat_fail_active = {"on": False}

        def replace_fail_and_block_stat(src, dst):
            stat_fail_active["on"] = True
            raise PermissionError("sharing violation")

        def stat_with_perm_err(path, *a, **kw):
            if stat_fail_active["on"] and str(path).endswith(".lock"):
                raise PermissionError("lock stat denied")
            return orig_stat(path, *a, **kw)

        try:
            with mock.patch.object(mod.os, "replace", side_effect=replace_fail_and_block_stat), \
                    mock.patch.object(mod.os, "stat", side_effect=stat_with_perm_err), \
                    mock.patch.object(mod.time, "sleep", return_value=None), \
                    mock.patch.object(mod.sys, "stdout", out_buf_os2), \
                    mock.patch.object(mod.sys, "stderr", err_buf_os2):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            stat_fail_active["on"] = False
            landed_head_c2 = self.head_sha()
            self.assertEqual(code, 2)
            self.assertFalse(lock_file.exists(), "failed-replace lock must be unlinked even when os.stat is denied")
            self.assertIn(landed_head_c2[:7], err_buf_os2.getvalue())
            self.assertIn("sharing violation", err_buf_os2.getvalue())
            self.assertEqual(out_buf_os2.getvalue().strip(), "")
        finally:
            stat_fail_active["on"] = False
            self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 3d. Concurrent client stages vB and saves vC before _IndexLock.acquire: partial-stage check runs under
        # lock and refuses exit 2, preserving the client's staged vB untouched.
        (self.root / "src/app.txt").write_text("v5d-init\n", encoding="utf-8")
        before_head_d = self.head_sha()
        orig_acquire = mod._IndexLock.acquire

        def concurrent_partial_stage_before_lock(self_lock):
            (self.root / "src/app.txt").write_text("v5d-concurrent-staged\n", encoding="utf-8")
            self.git("add", "src/app.txt")
            (self.root / "src/app.txt").write_text("v5d-worktree\n", encoding="utf-8")
            return orig_acquire(self_lock)

        out_buf_ps = io.StringIO()
        err_buf_ps = io.StringIO()
        try:
            with mock.patch.object(mod._IndexLock, "acquire", concurrent_partial_stage_before_lock), \
                    mock.patch.object(mod.sys, "stdout", out_buf_ps), \
                    mock.patch.object(mod.sys, "stderr", err_buf_ps):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            self.assertEqual(code, 2)
            self.assertIn("partially staged", err_buf_ps.getvalue())
            self.assertEqual(self.head_sha(), before_head_d)
            self.assertEqual(self.git("show", ":src/app.txt").stdout, "v5d-concurrent-staged\n")
            self.assertFalse(lock_file.exists())
        finally:
            self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 4. Interrupt immediately after os.replace publishes the committed index: next writer's lock survives release.
        (self.root / "src/app.txt").write_text("v6-staged\n", encoding="utf-8")

        def stage_then_edit_v7(root, paths, env=None):
            real_stage(root, paths, env=env)
            (self.root / "src/app.txt").write_text("v7-edited\n", encoding="utf-8")

        orig_replace = mod.os.replace

        def replace_then_next_writer_and_kb(src, dst):
            orig_replace(src, dst)
            lock_file.write_bytes(b"next-writer-lock")
            raise KeyboardInterrupt()

        out_buf3 = io.StringIO()
        err_buf3 = io.StringIO()
        try:
            with mock.patch.object(mod, "_stage_paths", side_effect=stage_then_edit_v7), \
                    mock.patch.object(mod.os, "replace", side_effect=replace_then_next_writer_and_kb), \
                    mock.patch.object(mod.sys, "stdout", out_buf3), \
                    mock.patch.object(mod.sys, "stderr", err_buf3):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            self.assertEqual(code, 0)
            self.assertTrue(lock_file.is_file(), "post-replace interrupt must never unlink next writer's lock")
            self.assertEqual(lock_file.read_bytes(), b"next-writer-lock")
            self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v7-edited\n")
            self.assertEqual(self.git("rev-parse", out_buf3.getvalue().strip()).stdout.strip(), self.head_sha())
        finally:
            lock_file.unlink(missing_ok=True)
        self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 4b. Post-replace interrupt + successor lock + PermissionError on os.stat: successor's lock is NEVER
        # opened, truncated, or unlinked.
        (self.root / "src/app.txt").write_text("v7b-staged\n", encoding="utf-8")
        stat_block_4b = {"on": False}

        def replace_then_successor_and_block_stat(src, dst):
            orig_replace(src, dst)
            lock_file.write_bytes(b"next-writer-unreadable-lock")
            stat_block_4b["on"] = True
            raise KeyboardInterrupt()

        def stat_block_for_4b(path, *a, **kw):
            if stat_block_4b["on"] and str(path).endswith(".lock"):
                raise PermissionError("successor lock stat denied")
            return orig_stat(path, *a, **kw)

        out_buf3b = io.StringIO()
        err_buf3b = io.StringIO()
        try:
            with mock.patch.object(mod.os, "replace", side_effect=replace_then_successor_and_block_stat), \
                    mock.patch.object(mod.os, "stat", side_effect=stat_block_for_4b), \
                    mock.patch.object(mod.sys, "stdout", out_buf3b), \
                    mock.patch.object(mod.sys, "stderr", err_buf3b):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
            stat_block_4b["on"] = False
            self.assertEqual(code, 0)
            self.assertTrue(lock_file.is_file(), "unreadable successor lock must never be unlinked")
            self.assertEqual(lock_file.read_bytes(), b"next-writer-unreadable-lock")
            self.assertEqual(self.git("rev-parse", out_buf3b.getvalue().strip()).stdout.strip(), self.head_sha())
        finally:
            stat_block_4b["on"] = False
            lock_file.unlink(missing_ok=True)
        self.git("reset", "-q", "HEAD", "--", "src/app.txt")

        # 5. Interrupt at os.fstat(fd) right after O_CREAT|O_EXCL: our own lock is unlinked and never stranded.
        (self.root / "src/app.txt").write_text("v8-staged\n", encoding="utf-8")
        before_head = self.head_sha()
        before_index = self.index_snapshot()
        out_buf4 = io.StringIO()
        err_buf4 = io.StringIO()
        with mock.patch.object(mod.os, "fstat", side_effect=KeyboardInterrupt()), \
                mock.patch.object(mod.sys, "stdout", out_buf4), \
                mock.patch.object(mod.sys, "stderr", err_buf4):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertFalse(lock_file.exists(), "interrupt at fstat must unlink our own newly created lock")
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)

        # 6. Stuck post-commit hook force-killed after HEAD already advanced (with a multiline commit message
        # AND a real commit-msg hook rewriting the subject AND caller's temp message file already deleted AND
        # an unrelated concurrent commit performing an R100 rename on HEAD from a separate index): helper
        # identifies OUR exact commit via GIT_REFLOG_ACTION, updates real_index so BOTH src/app.txt and both
        # sides of the rename match HEAD with empty cached diff, and releases the lock cleanly.
        (self.root / "src/rename-old.txt").write_text("rename-body\n", encoding="utf-8")
        self.git("add", "src/rename-old.txt")
        self.git("commit", "-q", "-m", "seed rename-old")
        (self.root / "src/app.txt").write_text("v9-post-commit-stuck\n", encoding="utf-8")
        temp_msg = self.root / ".git" / "temp-commit-msg.txt"
        temp_msg.write_text("first line of multiline subject\nsecond line of subject\n", encoding="utf-8")
        before_head_pc = self.head_sha()
        our_oid_box = {}
        commit_msg_hook = self.root / "scripts/hooks/commit-msg"
        commit_msg_hook.write_text(
            "#!/bin/sh\nprintf 'TICKET-99: rewritten subject\\n\\nTrailer: added-by-hook\\n' > \"$1\"\n",
            encoding="utf-8",
        )
        commit_msg_hook.chmod(0o755)

        def commit_then_concurrent_rename_then_kb(cmd, commit_stderr, **kwargs):
            env = kwargs.get("env")
            res = subprocess.run(cmd, capture_output=True, env=env, check=False)
            self.assertEqual(res.returncode, 0, res.stderr.decode("utf-8", errors="replace"))
            our_oid_box["oid"] = self.head_sha()
            temp_msg.unlink(missing_ok=True)
            # Another Git process launched by a post-commit hook (inheriting GIT_REFLOG_ACTION) performs an R100
            # rename through its own index while post-commit is stuck.
            other_idx = self.root / ".git" / "other-proc-index"
            other_env = dict(env, GIT_INDEX_FILE=str(other_idx))
            subprocess.run(["git", "-C", str(self.root), "read-tree", "HEAD"], env=other_env, check=True)
            (self.root / "src/rename-old.txt").rename(self.root / "src/rename-new.txt")
            subprocess.run(["git", "-C", str(self.root), "add", "-A", "src/rename-old.txt", "src/rename-new.txt"],
                           env=other_env, check=True)
            subprocess.run(["git", "-C", str(self.root), "-c", "core.logAllRefUpdates=true",
                            "-c", f"core.hooksPath={mod.os.devnull}", "commit",
                            "-q", "-m", "hook follow-up rename"],
                           env=other_env, check=True)
            other_idx.unlink(missing_ok=True)
            raise KeyboardInterrupt()

        out_buf_pc = io.StringIO()
        err_buf_pc = io.StringIO()
        try:
            with mock.patch.object(mod, "_run_git_commit", side_effect=commit_then_concurrent_rename_then_kb), \
                    mock.patch.object(mod.sys, "stdout", out_buf_pc), \
                    mock.patch.object(mod.sys, "stderr", err_buf_pc):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(temp_msg), "src/app.txt"])
        finally:
            commit_msg_hook.unlink(missing_ok=True)
        self.assertEqual(code, 0)
        head_after_pc = self.head_sha()
        self.assertNotEqual(our_oid_box["oid"], before_head_pc)
        self.assertNotEqual(our_oid_box["oid"], head_after_pc)
        self.assertEqual(self.git("rev-parse", out_buf_pc.getvalue().strip()).stdout.strip(), our_oid_box["oid"],
                         "must return OUR commit SHA, not the intervening unrelated rename commit's SHA")
        self.assertIn("interrupted after commit succeeded", err_buf_pc.getvalue())
        self.assertNotIn("index restored", err_buf_pc.getvalue())
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v9-post-commit-stuck\n")
        self.assertEqual(self.git("show", ":src/rename-new.txt").stdout, "rename-body\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertFalse(lock_file.exists())

        # 6b. While blocked in pre-commit, another invocation commits the EXACT SAME target content AND the EXACT
        # SAME commit message (-F msg) through its own index and our invocation is interrupted: because its reflog
        # entry lacks our unique GIT_REFLOG_ACTION token, our helper refuses to claim its SHA and exits 130.
        (self.root / "src/app.txt").write_text("v9b-same-content\n", encoding="utf-8")

        def other_proc_commits_same_target_during_precommit(cmd, commit_stderr, **kwargs):
            other_idx = self.root / ".git" / "other-proc-same-index"
            other_env = dict(mod.os.environ, GIT_INDEX_FILE=str(other_idx))
            subprocess.run(["git", "-C", str(self.root), "read-tree", "HEAD"], env=other_env, check=True)
            subprocess.run(["git", "-C", str(self.root), "add", "src/app.txt"], env=other_env, check=True)
            subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-F", str(msg)],
                           env=other_env, check=True)
            other_idx.unlink(missing_ok=True)
            raise KeyboardInterrupt()

        out_buf_6b = io.StringIO()
        err_buf_6b = io.StringIO()
        with mock.patch.object(mod, "_run_git_commit", side_effect=other_proc_commits_same_target_during_precommit), \
                mock.patch.object(mod.sys, "stdout", out_buf_6b), \
                mock.patch.object(mod.sys, "stderr", err_buf_6b):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertEqual(out_buf_6b.getvalue().strip(), "")
        self.assertIn("index restored", err_buf_6b.getvalue())
        self.assertFalse(lock_file.exists())
        self.git("reset", "-q", "HEAD")

        # 7. Interrupt during _stage_paths BEFORE _run_git_commit starts: never falsely returns pre-existing HEAD;
        # exits 130 with "index restored" and leaves HEAD and real_index unchanged.
        (self.root / "src/app.txt").write_text("v10-stage-interrupted\n", encoding="utf-8")
        before_head_st = self.head_sha()
        before_idx_st = self.index_snapshot()
        out_buf_st = io.StringIO()
        err_buf_st = io.StringIO()
        with mock.patch.object(mod, "_stage_paths", side_effect=KeyboardInterrupt()), \
                mock.patch.object(mod.sys, "stdout", out_buf_st), \
                mock.patch.object(mod.sys, "stderr", err_buf_st):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertEqual(out_buf_st.getvalue().strip(), "")
        self.assertIn("index restored", err_buf_st.getvalue())
        self.assertEqual(self.head_sha(), before_head_st)
        self.assertEqual(self.index_snapshot(), before_idx_st)
        self.assertFalse(lock_file.exists())

    def test_real_pre_commit_and_post_commit_hooks_do_not_inherit_reflog_token(self):
        """A real pre-commit or post-commit hook that creates its own commit (with recursive hooks disabled) must
        never inherit GIT_REFLOG_ACTION from section-commit.py: interrupting during pre-commit must exit 130
        without claiming the hook's SHA, and interrupting during post-commit must return our section commit's SHA."""
        import io
        import time

        mod = load_module()
        hooks_dir = self.root / ".git" / "test-hooks"
        hooks_dir.mkdir(parents=True, exist_ok=True)
        self.git("config", "core.hooksPath", hooks_dir.as_posix())
        lock_file = self.root / ".git" / "index.lock"

        def run_until_marker_then_interrupt(marker_path):
            def _runner(cmd, commit_stderr, env=None, landed=None):
                with mod.process_tree.Tree() as tree:
                    child = tree.start(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        env=env,
                    )
                    try:
                        for _ in range(200):
                            if marker_path.exists():
                                break
                            if child.poll() is not None:
                                out, err = child.communicate(timeout=5)
                                raise AssertionError(
                                    f"git commit exited early ({child.returncode}): "
                                    f"stdout={out!r} stderr={err!r}"
                                )
                            time.sleep(0.05)
                        self.assertTrue(marker_path.exists(), "real hook did not create its commit before timeout")
                        raise KeyboardInterrupt()
                    finally:
                        tree.end()
            return _runner

        # Part A: real pre-commit hook commits via a separate index with recursive hooks disabled, then stalls.
        (self.root / "src/app.txt").write_text("v-precommit-target\n", encoding="utf-8")
        msg_pre = self.write_msg("fix: interrupted in pre-commit hook\n")
        pre_marker = self.root / ".git" / "pre-commit-hook-done"
        pre_sep_idx = self.root / ".git" / "pre-hook-idx"
        pre_hook = hooks_dir / "pre-commit"
        pre_hook.write_bytes((
            "#!/bin/sh\n"
            "set -e\n"
            f"export GIT_INDEX_FILE='{pre_sep_idx.as_posix()}'\n"
            "git read-tree HEAD\n"
            "printf 'from-pre-commit\\n' > src/hook-pre.txt\n"
            "git add src/hook-pre.txt\n"
            "git -c core.hooksPath=/dev/null commit -q -m 'hook: pre-commit commit'\n"
            f"git rev-parse HEAD > '{pre_marker.as_posix()}.tmp'\n"
            f"mv '{pre_marker.as_posix()}.tmp' '{pre_marker.as_posix()}'\n"
            "sleep 30\n"
        ).encode("utf-8"))
        if mod.os.name != "nt":
            mod.os.chmod(pre_hook, 0o700)

        before_head_pre = self.head_sha()
        before_idx_pre = self.index_snapshot()
        out_pre = io.StringIO()
        err_pre = io.StringIO()
        try:
            with mock.patch.object(mod, "_run_git_commit", side_effect=run_until_marker_then_interrupt(pre_marker)), \
                    mock.patch.object(mod.sys, "stdout", out_pre), \
                    mock.patch.object(mod.sys, "stderr", err_pre):
                code_pre = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_pre), "src/app.txt"])
        finally:
            pre_hook.unlink(missing_ok=True)
            pre_sep_idx.unlink(missing_ok=True)
        hook_pre_oid = pre_marker.read_text(encoding="utf-8").strip()
        pre_marker.unlink(missing_ok=True)
        self.assertNotEqual(hook_pre_oid, before_head_pre)
        self.assertEqual(self.head_sha(), hook_pre_oid)
        self.assertEqual(code_pre, 130, f"pre-commit hook's commit must not be mistaken for ours: err={err_pre.getvalue()}")
        self.assertEqual(out_pre.getvalue().strip(), "")
        self.assertIn("index restored", err_pre.getvalue())
        self.assertEqual(self.index_snapshot()[0], before_idx_pre[0])
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v1\n")
        self.assertFalse(lock_file.exists())
        self.git("reset", "-q", "HEAD")

        # Part B: real post-commit hook commits via a separate index with recursive hooks disabled, then stalls.
        (self.root / "src/app.txt").write_text("v-postcommit-target\n", encoding="utf-8")
        msg_post = self.write_msg("fix: interrupted in post-commit hook\n")
        post_our_file = self.root / ".git" / "post-our-oid"
        post_marker = self.root / ".git" / "post-commit-hook-done"
        post_sep_idx = self.root / ".git" / "post-hook-idx"
        post_hook = hooks_dir / "post-commit"
        post_hook.write_bytes((
            "#!/bin/sh\n"
            "set -e\n"
            f"git rev-parse HEAD > '{post_our_file.as_posix()}'\n"
            f"export GIT_INDEX_FILE='{post_sep_idx.as_posix()}'\n"
            "git read-tree HEAD\n"
            "printf 'from-post-commit\\n' > src/hook-post.txt\n"
            "git add src/hook-post.txt\n"
            "git -c core.hooksPath=/dev/null commit -q -m 'hook: post-commit follow-up'\n"
            f"git rev-parse HEAD > '{post_marker.as_posix()}.tmp'\n"
            f"mv '{post_marker.as_posix()}.tmp' '{post_marker.as_posix()}'\n"
            "sleep 30\n"
        ).encode("utf-8"))
        if mod.os.name != "nt":
            mod.os.chmod(post_hook, 0o700)

        out_post = io.StringIO()
        err_post = io.StringIO()
        try:
            with mock.patch.object(mod, "_run_git_commit", side_effect=run_until_marker_then_interrupt(post_marker)), \
                    mock.patch.object(mod.sys, "stdout", out_post), \
                    mock.patch.object(mod.sys, "stderr", err_post):
                code_post = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_post), "src/app.txt"])
        finally:
            post_hook.unlink(missing_ok=True)
            post_sep_idx.unlink(missing_ok=True)
        our_post_oid = post_our_file.read_text(encoding="utf-8").strip()
        hook_post_oid = post_marker.read_text(encoding="utf-8").strip()
        post_our_file.unlink(missing_ok=True)
        post_marker.unlink(missing_ok=True)
        self.assertNotEqual(our_post_oid, hook_post_oid)
        self.assertEqual(self.head_sha(), hook_post_oid)
        self.assertEqual(code_post, 0, f"landed section commit must succeed: err={err_post.getvalue()}")
        returned_oid = self.git("rev-parse", out_post.getvalue().strip()).stdout.strip()
        self.assertEqual(returned_oid, our_post_oid,
                         "must return our section commit SHA, not the post-commit hook's follow-up SHA")
        self.assertEqual(self.git("show", ":src/app.txt").stdout, "v-postcommit-target\n")
        self.assertEqual(self.git("show", ":src/hook-post.txt").stdout, "from-post-commit\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        self.assertFalse(lock_file.exists())

        # Part C: real post-index-change hook fires during _stage_paths (git add) and creates a commit with
        # recursive hooks disabled; then git commit stalls in pre-commit and is interrupted. Because GIT_REFLOG_ACTION
        # is scoped solely to git commit (never passed to _stage_paths), recovery must NOT claim the hook's SHA.
        (self.root / "src/app.txt").write_text("v-postindex-target\n", encoding="utf-8")
        msg_idx = self.write_msg("fix: post-index-change hook during stage\n")
        idx_marker = self.root / ".git" / "post-index-hook-done"
        idx_sep = self.root / ".git" / "post-index-sep"
        post_index_hook = hooks_dir / "post-index-change"
        post_index_hook.write_bytes((
            "#!/bin/sh\n"
            "set -e\n"
            "case \"${GIT_INDEX_FILE:-}\" in *section-commit-idx-*) ;; *) exit 0 ;; esac\n"
            f"if [ -f '{idx_marker.as_posix()}' ]; then exit 0; fi\n"
            f"export GIT_INDEX_FILE='{idx_sep.as_posix()}'\n"
            "git -c core.hooksPath=/dev/null read-tree HEAD\n"
            "printf 'from-post-index\\n' > src/hook-post-index.txt\n"
            "git -c core.hooksPath=/dev/null add src/hook-post-index.txt\n"
            "git -c core.hooksPath=/dev/null commit -q -m 'hook: post-index-change commit'\n"
            f"git rev-parse HEAD > '{idx_marker.as_posix()}.tmp'\n"
            f"mv '{idx_marker.as_posix()}.tmp' '{idx_marker.as_posix()}'\n"
        ).encode("utf-8"))
        if mod.os.name != "nt":
            mod.os.chmod(post_index_hook, 0o700)

        before_head_idx = self.head_sha()
        before_snap_idx = self.index_snapshot()
        out_idx = io.StringIO()
        err_idx = io.StringIO()
        try:
            with mock.patch.object(mod, "_run_git_commit", side_effect=KeyboardInterrupt()), \
                    mock.patch.object(mod.sys, "stdout", out_idx), \
                    mock.patch.object(mod.sys, "stderr", err_idx):
                code_idx = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_idx), "src/app.txt"])
        finally:
            post_index_hook.unlink(missing_ok=True)
            idx_sep.unlink(missing_ok=True)
        hook_idx_oid = idx_marker.read_text(encoding="utf-8").strip()
        idx_marker.unlink(missing_ok=True)
        self.assertNotEqual(hook_idx_oid, before_head_idx)
        self.assertEqual(self.head_sha(), hook_idx_oid)
        self.assertEqual(code_idx, 130, f"post-index-change commit must not be claimed: err={err_idx.getvalue()}")
        self.assertEqual(out_idx.getvalue().strip(), "")
        self.assertIn("index restored", err_idx.getvalue())
        self.assertEqual(self.index_snapshot()[0], before_snap_idx[0])
        self.assertFalse(lock_file.exists())
        self.git("reset", "-q", "HEAD")

        # Part D: symlinked hook dispatcher (Finding 32): pre-commit and commit-msg pointing to one shared dispatcher
        # script must each observe their own hook name in `basename "$0"`, never the target's basename.
        dispatcher = self.root / ".git" / "shared-hook-dispatcher.sh"
        seen_names_log = self.root / ".git" / "dispatcher-seen.log"
        dispatcher.write_bytes((
            "#!/bin/sh\n"
            f"basename \"$0\" >> '{seen_names_log.as_posix()}'\n"
        ).encode("utf-8"))
        if mod.os.name != "nt":
            mod.os.chmod(dispatcher, 0o700)
        sym_pre = hooks_dir / "pre-commit"
        sym_msg = hooks_dir / "commit-msg"
        symlinks_created = False
        try:
            mod.os.symlink(dispatcher, sym_pre)
            mod.os.symlink(dispatcher, sym_msg)
            symlinks_created = True
        except OSError:
            symlinks_created = False
        try:
            if symlinks_created:
                (self.root / "src/app.txt").write_text("v-symlink-dispatch\n", encoding="utf-8")
                msg_sym = self.write_msg("fix: symlinked hook dispatcher\n")
                out_sym = io.StringIO()
                err_sym = io.StringIO()
                with mock.patch.object(mod.sys, "stdout", out_sym), mock.patch.object(mod.sys, "stderr", err_sym):
                    code_sym = mod.main(
                        ["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_sym), "src/app.txt"]
                    )
                self.assertEqual(code_sym, 0, f"symlinked hooks failed: {err_sym.getvalue()}")
                observed = seen_names_log.read_text(encoding="utf-8").splitlines()
                self.assertEqual(observed, ["pre-commit", "commit-msg"],
                                 f"dispatcher must observe hook names, not target name; saw {observed}")
            else:
                # Even without OS symlink privilege, verify _build_hook_shim_dir never calls Path.resolve() on the
                # hook entry (preserving leaf symlink names via os.path.abspath).
                shim_tmp = self.root / ".git" / "shim-check-tmp"
                shim_tmp.mkdir(parents=True, exist_ok=True)
                sym_pre.write_bytes(b"#!/bin/sh\nexit 0\n")
                sym_msg.write_bytes(b"#!/bin/sh\nexit 0\n")
                with mock.patch.object(mod.Path, "resolve", side_effect=AssertionError("must not resolve leaf hook")):
                    sdir = mod._build_hook_shim_dir(self.root, shim_tmp)
                self.assertIsNotNone(sdir)
                self.assertIn(b"/pre-commit'", (sdir / "pre-commit").read_bytes())
                self.assertIn(b"/commit-msg'", (sdir / "commit-msg").read_bytes())
        finally:
            sym_pre.unlink(missing_ok=True)
            sym_msg.unlink(missing_ok=True)
            dispatcher.unlink(missing_ok=True)
            seen_names_log.unlink(missing_ok=True)

        # Raw pathname byte preservation in _build_hook_shim_dir (Finding 31): only Git's single trailing line
        # terminator is removed (a POSIX trailing \r or space is preserved, and os.fsdecode keeps raw bytes).
        for fake_os, raw_out, expected_suffix in (
            ("posix", b"hooks-with-space \n", "hooks-with-space "),
            ("posix", b"hooks-with-cr\r\n", "hooks-with-cr\r"),
        ):
            with mock.patch.object(mod.os, "name", fake_os), \
                    mock.patch.object(mod, "_git", return_value=subprocess.CompletedProcess(
                        ["git"], 0, stdout=raw_out, stderr=b""
                    )):
                seen_paths = []

                def record_is_dir(p, _seen=seen_paths):
                    _seen.append(str(p))
                    return False

                with mock.patch.object(mod.Path, "is_dir", record_is_dir):
                    self.assertIsNone(mod._build_hook_shim_dir(self.root, self.root / ".git"))
                self.assertTrue(any(s.endswith(expected_suffix) for s in seen_paths),
                                f"expected {expected_suffix!r} preserved under {fake_os}, saw {seen_paths!r}")

    def test_interrupt_during_completed_process_construction_after_exit_zero_still_emits_sha(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-cp-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt in CompletedProcess after exit 0\n")
        before_head = self.head_sha()
        orig_cp = mod.subprocess.CompletedProcess
        fired = {"done": False}

        def interrupt_on_zero_commit(args, returncode, *rest, **kw):
            if not fired["done"] and returncode == 0 and isinstance(args, list) and "commit" in args:
                fired["done"] = True
                raise KeyboardInterrupt()
            return orig_cp(args, returncode, *rest, **kw)

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with mock.patch.object(mod.subprocess, "CompletedProcess", side_effect=interrupt_on_zero_commit), \
                mock.patch.object(mod.sys, "stdout", out_buf), \
                mock.patch.object(mod.sys, "stderr", err_buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertTrue(fired["done"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)

    def test_concurrent_staged_edit_during_hook_is_preserved_after_commit(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-committed\n", encoding="utf-8")
        msg = self.write_msg("fix: concurrent staged edit during hook\n")
        real_commit = mod._run_git_commit
        concurrent_add = {}

        def commit_with_concurrent_stage(cmd, commit_stderr, **kwargs):
            done = real_commit(cmd, commit_stderr, **kwargs)
            # While our parent process holds `<real_index>.lock`, another client cannot falsely succeed in staging.
            (self.root / "src/app.txt").write_text("v3-concurrent-staged\n", encoding="utf-8")
            concurrent_add["res"] = subprocess.run(
                ["git", "-C", str(self.root), "add", "src/app.txt"],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            return done

        with mock.patch.object(mod, "_run_git_commit", side_effect=commit_with_concurrent_stage):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertNotEqual(concurrent_add["res"].returncode, 0)
        self.assertIn("index.lock", concurrent_add["res"].stderr)
        self.assertEqual(self.git("show", "HEAD:src/app.txt").stdout, "v2-committed\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")

    def test_interrupt_during_post_commit_forwarding_still_emits_sha_and_never_claims_rollback(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-forward-interrupt\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt during post-commit forwarding\n")
        before_head = self.head_sha()
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        real_commit = mod._run_git_commit
        real_write = mod._write_stderr_bytes
        committed = {"done": False}

        def run_then_mark(cmd, commit_stderr, **kwargs):
            done = real_commit(cmd, commit_stderr, **kwargs)
            committed["done"] = True
            return done

        def interrupt_after_commit(data):
            if committed["done"]:
                raise KeyboardInterrupt()
            return real_write(data)

        with mock.patch.object(mod, "_run_git_commit", side_effect=run_then_mark), \
                mock.patch.object(mod, "_write_stderr_bytes", side_effect=interrupt_after_commit), \
                mock.patch.object(mod.sys, "stdout", out_buf), \
                mock.patch.object(mod.sys, "stderr", err_buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)
        self.assertIn("interrupted after commit succeeded", err_buf.getvalue())
        self.assertNotIn("index restored", err_buf.getvalue())

    def test_unreadable_real_index_during_hook_does_not_suppress_committed_sha(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-unreadable-index\n", encoding="utf-8")
        msg = self.write_msg("fix: unreadable real index during hook\n")
        before_head = self.head_sha()
        real_commit = mod._run_git_commit
        real_index = self.root / ".git" / "index"
        saved_index = None

        def commit_while_real_index_corrupted(cmd, commit_stderr, **kwargs):
            nonlocal saved_index
            done = real_commit(cmd, commit_stderr, **kwargs)
            saved_index = real_index.read_bytes()
            real_index.write_bytes(b"corrupt-index-bytes")
            return done

        out_buf = io.StringIO()
        try:
            with mock.patch.object(mod, "_run_git_commit", side_effect=commit_while_real_index_corrupted), \
                    mock.patch.object(mod.sys, "stdout", out_buf):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        finally:
            if saved_index is not None:
                real_index.write_bytes(saved_index)
        self.assertEqual(code, 0)
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)

    def test_staged_rename_refuses_when_source_is_omitted(self):
        self.git("mv", "src/app.txt", "src/renamed.txt")
        msg = self.write_msg("fix: destination only\n")
        before_index = self.index_snapshot()
        res = self.run_cli("D00 T01 §1", msg, "src/renamed.txt")
        self.assertEqual(res.returncode, 2)
        self.assertIn("src/app.txt", res.stderr)
        self.assertEqual(self.index_snapshot(), before_index)

    def test_keyboard_interrupt_never_mutates_real_index_even_without_update_index(self):
        import io
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-interrupt-locked\n", encoding="utf-8")
        msg = self.write_msg("fix: interrupt locked\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()
        real_git = mod._git

        def interrupt_commit(cmd, commit_stderr, **kwargs):
            raise KeyboardInterrupt()

        def fail_update_index(root, *args, **kwargs):
            if args and args[0] == "update-index":
                return subprocess.CompletedProcess(args, 128, b"", b"index.lock exists")
            return real_git(root, *args, **kwargs)

        buf = io.StringIO()
        with mock.patch.object(mod, "_run_git_commit", side_effect=interrupt_commit), \
                mock.patch.object(mod, "_git", side_effect=fail_update_index), \
                mock.patch.object(mod.sys, "stderr", buf):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        self.assertEqual(code, 130)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertIn("index restored", buf.getvalue())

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
        real_commit = mod._run_git_commit
        raw_warning = b"warning: raw-bytes-\xff-stage\n"
        raw_commit_tail = b"\xfe-hook-byte\n"

        def warn_on_add(root, *args, **kwargs):
            done = real_git(root, *args, **kwargs)
            if args and args[0] == "add":
                return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr + raw_warning)
            return done

        def add_raw_commit_bytes(cmd, commit_stderr, **kwargs):
            done = real_commit(cmd, commit_stderr, **kwargs)
            return subprocess.CompletedProcess(done.args, done.returncode, done.stdout + raw_commit_tail, done.stderr)

        raw_err = io.BytesIO()
        raw_out = io.StringIO()

        class FakeStderr:
            buffer = raw_err

            def write(self, s):
                raw_err.write(s.encode("utf-8"))

            def flush(self):
                pass

        with mock.patch.object(mod, "_git", side_effect=warn_on_add), \
                mock.patch.object(mod, "_run_git_commit", side_effect=add_raw_commit_bytes), \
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

    def test_staging_error_leaves_real_index_untouched_without_update_index(self):
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2\n", encoding="utf-8")
        (self.root / "src/second.txt").write_text("second\n", encoding="utf-8")
        msg = self.write_msg("fix: staging error\n")
        before_index = self.index_snapshot()
        real_git = mod._git

        def fail_second_and_update_index(root, *args, **kwargs):
            if len(args) >= 4 and args[0] == "add" and args[-1] == "src/second.txt":
                return subprocess.CompletedProcess(args, 128, b"", b"stage fail")
            if args and args[0] == "update-index":
                return subprocess.CompletedProcess(args, 128, b"", b"index locked")
            return real_git(root, *args, **kwargs)

        with mock.patch.object(mod, "_git", side_effect=fail_second_and_update_index):
            import io
            buf = io.StringIO()
            with mock.patch.object(mod.sys, "stderr", buf):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg),
                                 "src/app.txt", "src/second.txt"])
        self.assertEqual(code, 2)
        self.assertIn("stage fail", buf.getvalue())
        self.assertEqual(self.index_snapshot(), before_index)
        self.assertFalse((self.root / ".git" / "index.lock").exists())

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

    def test_sha256_repo_with_full_abbrev_returns_exact_64_char_sha_on_stdout(self):
        mod = load_module()
        sha64 = "a" * 64
        self.assertEqual(mod._extract_commit_sha(f"[main {sha64}] msg\n 1 file changed\n"), sha64)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            todo = repo / "todo/00-workspace"
            todo.mkdir(parents=True)
            (todo / "TODO-01-a.md").write_text(
                todo_file([(1, "First", 0, "none", "--")]),
                encoding="utf-8",
            )
            (repo / "src").mkdir(exist_ok=True)
            (repo / "src/app.txt").write_text("v1\n", encoding="utf-8")

            def rgit(*args):
                return subprocess.run(
                    ["git", "-C", str(repo), *args],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )

            rgit("init", "--object-format=sha256", "-q")
            rgit("config", "user.email", "t@example.com")
            rgit("config", "user.name", "T")
            rgit("config", "core.autocrlf", "false")
            rgit("config", "core.abbrev", "64")
            rgit("add", "-A")
            rgit("commit", "-qm", "seed")

            (repo / "src/app.txt").write_text("v2-sha256\n", encoding="utf-8")
            msg = repo / ".git" / "commit-msg.txt"
            msg.write_text("fix: sha256 commit\n", encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(SCRIPT), "--repo", str(repo), "--ref", "D00 T01 §1",
                 "-F", str(msg), "src/app.txt"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            out_sha = res.stdout.strip()
            head = rgit("rev-parse", "HEAD").stdout.strip()
            self.assertEqual(len(head), 64)
            self.assertEqual(res.stdout, head + "\n")
            self.assertEqual(out_sha, head)

    def test_live_hook_stderr_is_observed_before_interruption_and_index_is_restored(self):
        import os
        import signal
        import threading

        release = self.root / ".git" / "hook-release"
        interrupt = self.root / ".git" / "trigger-interrupt"
        hook_pid_file = self.root / ".git" / "hook.pid"
        git_pid_file = self.root / ".git" / "git.pid"
        hook_py = self.root / ".git" / "blocking_hook.py"
        hook_py.write_text(
            "import os, pathlib, signal, sys, time\n"
            "if hasattr(signal, 'SIGINT'):\n"
            "    signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            f"release = pathlib.Path({str(release)!r})\n"
            f"pathlib.Path({str(hook_pid_file)!r}).write_text(str(os.getpid()), encoding='utf-8')\n"
            "sys.stderr.write('LIVE-HOOK-DIAGNOSTIC\\n')\n"
            "sys.stderr.flush()\n"
            "deadline = time.monotonic() + 30.0\n"
            "while not release.exists() and time.monotonic() < deadline:\n"
            "    time.sleep(0.05)\n"
            "sys.exit(1)\n",
            encoding="utf-8",
        )
        hook = self.root / "scripts/hooks/pre-commit"
        hook.write_text(
            f"#!/bin/sh\nexec {sys.executable.replace(chr(92), '/')!r} {str(hook_py).replace(chr(92), '/')!r}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)

        (self.root / "src/app.txt").write_text("v2-live-stderr\n", encoding="utf-8")
        msg = self.write_msg("fix: live hook stderr\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        driver = (
            "import importlib.util, os, pathlib, threading, time, _thread\n"
            f"trigger = pathlib.Path({str(interrupt)!r})\n"
            f"git_pid_file = pathlib.Path({str(git_pid_file)!r})\n"
            "if os.name == 'nt':\n"
            "    def watch():\n"
            "        end = time.monotonic() + 30.0\n"
            "        while not trigger.exists() and time.monotonic() < end:\n"
            "            time.sleep(0.05)\n"
            "        if trigger.exists():\n"
            "            _thread.interrupt_main()\n"
            "    threading.Thread(target=watch, daemon=True).start()\n"
            f"spec = importlib.util.spec_from_file_location('sc', {str(SCRIPT)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "_orig_start = mod.process_tree.Tree.start\n"
            "def _rec_start(self_t, *a, **kw):\n"
            "    c = _orig_start(self_t, *a, **kw)\n"
            "    git_pid_file.write_text(str(c.pid), encoding='utf-8')\n"
            "    return c\n"
            "mod.process_tree.Tree.start = _rec_start\n"
            "mod.INTERRUPT_GRACE_SECONDS = 1.0\n"
            f"raise SystemExit(mod.main(['--repo', {str(self.root)!r}, '--ref', 'D00 T01 §1', "
            f"'-F', {str(msg)!r}, 'src/app.txt']))\n"
        )

        extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                 else {"start_new_session": True})
        proc = subprocess.Popen(
            [sys.executable, "-u", "-c", driver],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **extra,
        )

        seen_live = threading.Event()
        chunks = []

        def drain_stderr():
            for line in iter(proc.stderr.readline, b""):
                chunks.append(line)
                if b"LIVE-HOOK-DIAGNOSTIC" in line:
                    seen_live.set()

        def pid_alive(pid):
            if os.name == "nt":
                import ctypes
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.OpenProcess.restype = ctypes.c_void_p
                kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                handle = kernel32.OpenProcess(0x00100000, False, pid)
                if not handle:
                    return False
                try:
                    return kernel32.WaitForSingleObject(handle, 0) == 0x00000102
                finally:
                    kernel32.CloseHandle(handle)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return False
            return True

        reader = threading.Thread(target=drain_stderr, daemon=True)
        reader.start()
        try:
            self.assertTrue(
                seen_live.wait(timeout=20.0),
                f"hook diagnostic did not stream live before interrupt; got {b''.join(chunks)!r}",
            )
            self.assertIsNone(proc.poll(), "helper exited before interruption; hook must still be waiting")
            hook_pid = int(hook_pid_file.read_text(encoding="utf-8").strip())
            if os.name == "nt":
                interrupt.write_text("go\n", encoding="utf-8")
            else:
                os.kill(proc.pid, signal.SIGINT)
            try:
                proc.wait(timeout=20.0)
            except subprocess.TimeoutExpired:
                self.fail("section-commit.py did not exit after interrupt")
            out = proc.stdout.read()
            # Hook must already be dead before teardown writes the release file.
            self.assertFalse(pid_alive(hook_pid), f"blocked hook pid {hook_pid} survived interruption")
        finally:
            release.write_text("stop\n", encoding="utf-8")
            if os.name != "nt":
                for pfile in (git_pid_file, hook_pid_file):
                    if pfile.is_file():
                        try:
                            gpid = int(pfile.read_text(encoding="utf-8").strip())
                            if pid_alive(gpid):
                                os.killpg(os.getpgid(gpid), signal.SIGKILL)
                        except (OSError, ValueError):
                            pass
            if proc.poll() is None:
                if os.name == "nt":
                    taskkill = shutil.which("taskkill")
                    if taskkill:
                        subprocess.run([taskkill, "/T", "/F", "/PID", str(proc.pid)],
                                       capture_output=True, timeout=30, check=False)
                    else:
                        proc.kill()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    proc.wait(timeout=10.0)
                except subprocess.TimeoutExpired:
                    pass
            reader.join(timeout=5.0)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

        self.assertEqual(proc.returncode, 130, f"stderr={b''.join(chunks)!r}")
        self.assertEqual(out, b"")
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index, f"stderr={b''.join(chunks)!r}")

    def test_interrupt_when_git_commit_finishes_zero_returns_sha_without_rollback(self):
        import io
        import time
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-finish-during-grace\n", encoding="utf-8")
        msg = self.write_msg("fix: finish during grace\n")
        before_head = self.head_sha()

        started = self.root / ".git" / "finish-grace-started"
        release = self.root / ".git" / "finish-grace-release"
        hook_py = self.root / ".git" / "finish_grace_hook.py"
        hook_py.write_text(
            "import pathlib, signal, sys, time\n"
            "if hasattr(signal, 'SIGINT'):\n"
            "    signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            f"pathlib.Path({str(started)!r}).write_text('1', encoding='utf-8')\n"
            f"release = pathlib.Path({str(release)!r})\n"
            "end = time.monotonic() + 10.0\n"
            "while not release.exists() and time.monotonic() < end:\n"
            "    time.sleep(0.02)\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        hook = self.root / "scripts/hooks/pre-commit"
        hook.write_text(
            f"#!/bin/sh\nexec {sys.executable.replace(chr(92), '/')!r} {str(hook_py).replace(chr(92), '/')!r}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)

        # Synchronize: wait until the hook is running, then release it to exit 0 and raise KeyboardInterrupt so
        # git commit deterministically finishes exit 0 inside the cancellation grace window.
        orig_start = mod.process_tree.Tree.start
        raised = {"done": False}

        def start_and_interrupt_wait(tree_self, *args, **kwargs):
            child = orig_start(tree_self, *args, **kwargs)
            orig_wait = child.wait

            def wait_once_interrupt(*wargs, **wkwargs):
                if not raised["done"] and started.exists():
                    raised["done"] = True
                    release.write_text("go\n", encoding="utf-8")
                    raise KeyboardInterrupt()
                return orig_wait(*wargs, **wkwargs)

            child.wait = wait_once_interrupt
            return child

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        try:
            with mock.patch.object(mod.process_tree.Tree, "start", start_and_interrupt_wait), \
                    mock.patch.object(mod.sys, "stdout", out_buf), \
                    mock.patch.object(mod.sys, "stderr", err_buf):
                code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        finally:
            release.write_text("go\n", encoding="utf-8")

        self.assertTrue(raised["done"], "KeyboardInterrupt did not fire while git commit was running")
        self.assertEqual(code, 0, err_buf.getvalue())
        new_head = self.head_sha()
        self.assertNotEqual(new_head, before_head)
        self.assertEqual(self.git("rev-parse", out_buf.getvalue().strip()).stdout.strip(), new_head)
        self.assertEqual(self.git("diff", "--cached", "--name-only").stdout.strip(), "")
        del time

    def test_interrupt_past_grace_period_kills_stuck_tree_clears_lock_and_exits_130(self):
        import os
        import signal
        import threading

        release = self.root / ".git" / "stuck-hook-release"
        self_exited = self.root / ".git" / "stuck-hook-self-exited"
        forced_kill = self.root / ".git" / "stuck-forced-kill"
        interrupt = self.root / ".git" / "stuck-trigger-interrupt"
        hook_pid_file = self.root / ".git" / "stuck-hook.pid"
        git_pid_file = self.root / ".git" / "stuck-git.pid"
        hook_py = self.root / ".git" / "stuck_hook.py"
        hook_py.write_text(
            "import os, pathlib, signal, sys, time\n"
            "if hasattr(signal, 'SIGINT'):\n"
            "    signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            "if hasattr(signal, 'SIGTERM'):\n"
            "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"release = pathlib.Path({str(release)!r})\n"
            f"self_exited = pathlib.Path({str(self_exited)!r})\n"
            f"pathlib.Path({str(hook_pid_file)!r}).write_text(str(os.getpid()), encoding='utf-8')\n"
            "sys.stderr.write('STUCK-HOOK-DIAGNOSTIC\\n')\n"
            "sys.stderr.flush()\n"
            "deadline = time.monotonic() + 30.0\n"
            "while not release.exists() and time.monotonic() < deadline:\n"
            "    time.sleep(0.05)\n"
            "self_exited.write_text('1', encoding='utf-8')\n"
            "sys.exit(1)\n",
            encoding="utf-8",
        )
        hook = self.root / "scripts/hooks/pre-commit"
        hook.write_text(
            f"#!/bin/sh\nexec {sys.executable.replace(chr(92), '/')!r} {str(hook_py).replace(chr(92), '/')!r}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)

        (self.root / "src/app.txt").write_text("v2-stuck-grace\n", encoding="utf-8")
        msg = self.write_msg("fix: stuck past grace\n")
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        driver = (
            "import importlib.util, os, pathlib, threading, time, _thread\n"
            f"trigger = pathlib.Path({str(interrupt)!r})\n"
            f"git_pid_file = pathlib.Path({str(git_pid_file)!r})\n"
            f"hook_pid_file = pathlib.Path({str(hook_pid_file)!r})\n"
            f"forced_kill = pathlib.Path({str(forced_kill)!r})\n"
            "if os.name == 'nt':\n"
            "    def watch():\n"
            "        end = time.monotonic() + 30.0\n"
            "        while not trigger.exists() and time.monotonic() < end:\n"
            "            time.sleep(0.05)\n"
            "        if trigger.exists():\n"
            "            _thread.interrupt_main()\n"
            "    threading.Thread(target=watch, daemon=True).start()\n"
            f"spec = importlib.util.spec_from_file_location('sc', {str(SCRIPT)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "_orig_start = mod.process_tree.Tree.start\n"
            "_orig_end = mod.process_tree.Tree.end\n"
            "_started = []\n"
            "def _rec_start(self_t, *a, **kw):\n"
            "    c = _orig_start(self_t, *a, **kw)\n"
            "    _started.append(c)\n"
            "    git_pid_file.write_text(str(c.pid), encoding='utf-8')\n"
            "    return c\n"
            "def _rec_end(self_t, *a, **kw):\n"
            "    alive = bool(_started and _started[-1].poll() is None)\n"
            "    if not alive and os.name != 'nt' and hook_pid_file.is_file():\n"
            "        try:\n"
            "            os.kill(int(hook_pid_file.read_text(encoding='utf-8').strip()), 0)\n"
            "            alive = True\n"
            "        except (OSError, ValueError):\n"
            "            pass\n"
            "    if alive:\n"
            "        forced_kill.write_text('1', encoding='utf-8')\n"
            "    return _orig_end(self_t, *a, **kw)\n"
            "mod.process_tree.Tree.start = _rec_start\n"
            "mod.process_tree.Tree.end = _rec_end\n"
            "mod.INTERRUPT_GRACE_SECONDS = 0.25\n"
            f"raise SystemExit(mod.main(['--repo', {str(self.root)!r}, '--ref', 'D00 T01 §1', "
            f"'-F', {str(msg)!r}, 'src/app.txt']))\n"
        )

        extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                 else {"start_new_session": True})
        proc = subprocess.Popen(
            [sys.executable, "-u", "-c", driver],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **extra,
        )

        seen_live = threading.Event()
        chunks = []

        def drain_stderr():
            for line in iter(proc.stderr.readline, b""):
                chunks.append(line)
                if b"STUCK-HOOK-DIAGNOSTIC" in line:
                    seen_live.set()

        def pid_alive(pid):
            if os.name == "nt":
                import ctypes
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.OpenProcess.restype = ctypes.c_void_p
                kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                handle = kernel32.OpenProcess(0x00100000, False, pid)
                if not handle:
                    return False
                try:
                    return kernel32.WaitForSingleObject(handle, 0) == 0x00000102
                finally:
                    kernel32.CloseHandle(handle)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return False
            return True

        reader = threading.Thread(target=drain_stderr, daemon=True)
        reader.start()
        try:
            self.assertTrue(
                seen_live.wait(timeout=20.0),
                f"stuck hook diagnostic did not stream live; got {b''.join(chunks)!r}",
            )
            self.assertIsNone(proc.poll())
            hook_pid = int(hook_pid_file.read_text(encoding="utf-8").strip())
            if os.name == "nt":
                interrupt.write_text("go\n", encoding="utf-8")
            else:
                os.kill(proc.pid, signal.SIGINT)
            try:
                proc.wait(timeout=20.0)
            except subprocess.TimeoutExpired:
                self.fail("section-commit.py did not exit after forced grace-period cleanup")
            out = proc.stdout.read()
            self.assertFalse(pid_alive(hook_pid), f"stuck hook pid {hook_pid} survived forced cleanup")
        finally:
            release.write_text("stop\n", encoding="utf-8")
            if os.name != "nt":
                for pfile in (git_pid_file, hook_pid_file):
                    if pfile.is_file():
                        try:
                            gpid = int(pfile.read_text(encoding="utf-8").strip())
                            if pid_alive(gpid):
                                os.killpg(os.getpgid(gpid), signal.SIGKILL)
                        except (OSError, ValueError):
                            pass
            if proc.poll() is None:
                if os.name == "nt":
                    taskkill = shutil.which("taskkill")
                    if taskkill:
                        subprocess.run([taskkill, "/T", "/F", "/PID", str(proc.pid)],
                                       capture_output=True, timeout=30, check=False)
                    else:
                        proc.kill()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    proc.wait(timeout=10.0)
                except subprocess.TimeoutExpired:
                    pass
            reader.join(timeout=5.0)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

        self.assertEqual(proc.returncode, 130, f"stderr={b''.join(chunks)!r}")
        self.assertEqual(out, b"")
        self.assertFalse(self_exited.exists(), "stuck hook exited on its own instead of being terminated")
        self.assertTrue(forced_kill.exists(), "real git commit did not reach forced tree.end() past grace expiry")
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index, f"stderr={b''.join(chunks)!r}")
        self.assertFalse((self.root / ".git" / "index.lock").exists())

        # Also verify the TimeoutExpired forced-kill branch re-raises KeyboardInterrupt (exit 130),
        # mocks os.killpg so no real process group is signalled on POSIX, and never unlinks a concurrent lock.
        mod = load_module()
        (self.root / "src/app.txt").write_text("v2-timeout-expired\n", encoding="utf-8")
        fake_lock = self.root / ".git" / "index.lock"

        class StuckChild:
            pid = 999999
            returncode = None
            stdout = None
            stderr = None
            waits = 0

            def poll(self):
                return None

            def wait(self, timeout=None):
                self.waits += 1
                if self.waits == 1:
                    raise KeyboardInterrupt()
                raise subprocess.TimeoutExpired(["git"], timeout)

        class DummyTree:
            kernel32 = None
            members_lock = threading.Lock()
            members = {}
            ended = False

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def start(self, *a, **kw):
                return StuckChild()

            def end(self):
                self.ended = True

        dummy = DummyTree()
        killpg_calls = []
        fake_lock.write_bytes(b"concurrent-writer-lock")
        try:
            with mock.patch.object(mod, "INTERRUPT_GRACE_SECONDS", 0.05), \
                    mock.patch.object(mod.process_tree, "Tree", return_value=dummy), \
                    mock.patch.object(mod.os, "killpg", side_effect=lambda p, s: killpg_calls.append((p, s)), create=True):
                with self.assertRaises(KeyboardInterrupt):
                    mod._run_git_commit(["git", "commit"], subprocess.PIPE)
            self.assertTrue(dummy.ended)
            if os.name != "nt":
                self.assertEqual(killpg_calls, [(999999, signal.SIGINT), (999999, signal.SIGTERM)])
            self.assertTrue(fake_lock.is_file(), "forced cleanup must never unlink a lock it does not own")
            self.assertEqual(fake_lock.read_bytes(), b"concurrent-writer-lock")
        finally:
            fake_lock.unlink(missing_ok=True)

        # Verify an early interrupt arriving before the hook starts still force-kills the tree after grace expiry
        # (never via the release file), leaves the real index unlocked and restored, and exits 130.
        import io
        release.unlink(missing_ok=True)
        self_exited.unlink(missing_ok=True)
        (self.root / "src/app.txt").write_text("v2-early-interrupt\n", encoding="utf-8")
        before_early_index = self.index_snapshot()
        before_early_head = self.head_sha()
        orig_start = mod.process_tree.Tree.start
        fired = {"done": False}

        def start_early_kb(tree_self, *a, **kw):
            child = orig_start(tree_self, *a, **kw)
            orig_wait = child.wait

            def wait_early_kb(*wa, **wkw):
                if not fired["done"]:
                    fired["done"] = True
                    raise KeyboardInterrupt()
                return orig_wait(*wa, **wkw)

            child.wait = wait_early_kb
            return child

        early_out = io.StringIO()
        early_err = io.StringIO()
        try:
            with mock.patch.object(mod.process_tree.Tree, "start", start_early_kb), \
                    mock.patch.object(mod.sys, "stdout", early_out), \
                    mock.patch.object(mod.sys, "stderr", early_err):
                early_code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg), "src/app.txt"])
        finally:
            release.write_text("stop\n", encoding="utf-8")
        self.assertEqual(early_code, 130, early_err.getvalue())
        self.assertEqual(early_out.getvalue(), "")
        self.assertFalse(self_exited.exists(), "early-interrupt hook exited on its own instead of being terminated")
        self.assertEqual(self.head_sha(), before_early_head)
        self.assertEqual(self.index_snapshot(), before_early_index)
        self.assertFalse((self.root / ".git" / "index.lock").exists())

        # Replace the hook with a passing one and verify a follow-up commit succeeds with no manual lock removal.
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)
        ok = self.run_cli("D00 T01 §1", msg, "src/app.txt")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(self.git("rev-parse", ok.stdout.strip()).stdout.strip(), self.head_sha())

    def test_forced_cleanup_with_alternate_git_index_file_clears_alternate_lock_and_spares_default_lock(self):
        import os
        import signal
        import threading

        alt_index = self.root / ".git" / "alternate-index"
        shutil.copyfile(self.root / ".git" / "index", alt_index)
        alt_lock = Path(str(alt_index) + ".lock")
        default_lock = self.root / ".git" / "index.lock"

        env = dict(os.environ, GIT_INDEX_FILE=str(alt_index))

        def alt_git(*args):
            return subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                check=True,
            )

        release = self.root / ".git" / "alt-hook-release"
        forced_kill = self.root / ".git" / "alt-forced-kill"
        interrupt = self.root / ".git" / "alt-trigger-interrupt"
        hook_pid_file = self.root / ".git" / "alt-hook.pid"
        git_pid_file = self.root / ".git" / "alt-git.pid"
        hook_py = self.root / ".git" / "alt_stuck_hook.py"
        hook_py.write_text(
            "import os, pathlib, signal, sys, time\n"
            "if hasattr(signal, 'SIGINT'):\n"
            "    signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            "if hasattr(signal, 'SIGTERM'):\n"
            "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"release = pathlib.Path({str(release)!r})\n"
            f"pathlib.Path({str(hook_pid_file)!r}).write_text(str(os.getpid()), encoding='utf-8')\n"
            "sys.stderr.write('ALT-STUCK-HOOK\\n')\n"
            "sys.stderr.flush()\n"
            "deadline = time.monotonic() + 30.0\n"
            "while not release.exists() and time.monotonic() < deadline:\n"
            "    time.sleep(0.05)\n"
            "sys.exit(1)\n",
            encoding="utf-8",
        )
        hook = self.root / "scripts/hooks/pre-commit"
        hook.write_text(
            f"#!/bin/sh\nexec {sys.executable.replace(chr(92), '/')!r} {str(hook_py).replace(chr(92), '/')!r}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)

        (self.root / "src/app.txt").write_text("v2-alt-index\n", encoding="utf-8")
        msg = self.write_msg("fix: alternate index forced cleanup\n")
        before_alt_stage = alt_git("ls-files", "--stage").stdout
        before_head = self.head_sha()

        driver = (
            "import importlib.util, os, pathlib, threading, time, _thread\n"
            f"trigger = pathlib.Path({str(interrupt)!r})\n"
            f"git_pid_file = pathlib.Path({str(git_pid_file)!r})\n"
            f"hook_pid_file = pathlib.Path({str(hook_pid_file)!r})\n"
            f"forced_kill = pathlib.Path({str(forced_kill)!r})\n"
            "if os.name == 'nt':\n"
            "    def watch():\n"
            "        end = time.monotonic() + 30.0\n"
            "        while not trigger.exists() and time.monotonic() < end:\n"
            "            time.sleep(0.05)\n"
            "        if trigger.exists():\n"
            "            _thread.interrupt_main()\n"
            "    threading.Thread(target=watch, daemon=True).start()\n"
            f"spec = importlib.util.spec_from_file_location('sc', {str(SCRIPT)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "_orig_start = mod.process_tree.Tree.start\n"
            "_orig_end = mod.process_tree.Tree.end\n"
            "_started = []\n"
            "def _rec_start(self_t, *a, **kw):\n"
            "    c = _orig_start(self_t, *a, **kw)\n"
            "    _started.append(c)\n"
            "    git_pid_file.write_text(str(c.pid), encoding='utf-8')\n"
            "    return c\n"
            "def _rec_end(self_t, *a, **kw):\n"
            "    alive = bool(_started and _started[-1].poll() is None)\n"
            "    if not alive and os.name != 'nt' and hook_pid_file.is_file():\n"
            "        try:\n"
            "            os.kill(int(hook_pid_file.read_text(encoding='utf-8').strip()), 0)\n"
            "            alive = True\n"
            "        except (OSError, ValueError):\n"
            "            pass\n"
            "    if alive:\n"
            "        forced_kill.write_text('1', encoding='utf-8')\n"
            "    return _orig_end(self_t, *a, **kw)\n"
            "mod.process_tree.Tree.start = _rec_start\n"
            "mod.process_tree.Tree.end = _rec_end\n"
            "mod.INTERRUPT_GRACE_SECONDS = 0.25\n"
            f"raise SystemExit(mod.main(['--repo', {str(self.root)!r}, '--ref', 'D00 T01 §1', "
            f"'-F', {str(msg)!r}, 'src/app.txt']))\n"
        )

        extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                 else {"start_new_session": True})
        proc = subprocess.Popen(
            [sys.executable, "-u", "-c", driver],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            **extra,
        )

        seen_live = threading.Event()
        chunks = []

        def drain_stderr():
            for line in iter(proc.stderr.readline, b""):
                chunks.append(line)
                if b"ALT-STUCK-HOOK" in line:
                    seen_live.set()

        reader = threading.Thread(target=drain_stderr, daemon=True)
        reader.start()
        try:
            self.assertTrue(seen_live.wait(timeout=20.0), f"got {b''.join(chunks)!r}")
            # Simulate a concurrent git process acquiring the default .git/index.lock after start.
            default_lock.write_bytes(b"concurrent-default-index-lock")
            if os.name == "nt":
                interrupt.write_text("go\n", encoding="utf-8")
            else:
                os.kill(proc.pid, signal.SIGINT)
            proc.wait(timeout=20.0)
            out = proc.stdout.read()
        finally:
            release.write_text("stop\n", encoding="utf-8")
            if os.name != "nt":
                for pfile in (git_pid_file, hook_pid_file):
                    if pfile.is_file():
                        try:
                            gpid = int(pfile.read_text(encoding="utf-8").strip())
                            os.killpg(os.getpgid(gpid), signal.SIGKILL)
                        except (OSError, ValueError):
                            pass
            if proc.poll() is None:
                if os.name == "nt":
                    taskkill = shutil.which("taskkill")
                    if taskkill:
                        subprocess.run([taskkill, "/T", "/F", "/PID", str(proc.pid)],
                                       capture_output=True, timeout=30, check=False)
                    else:
                        proc.kill()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    proc.wait(timeout=10.0)
                except subprocess.TimeoutExpired:
                    pass
            reader.join(timeout=5.0)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

        self.assertEqual(proc.returncode, 130, f"stderr={b''.join(chunks)!r}")
        self.assertEqual(out, b"")
        self.assertTrue(forced_kill.exists(), "alternate-index git commit did not reach forced tree.end()")
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(alt_git("ls-files", "--stage").stdout, before_alt_stage)
        self.assertFalse(alt_lock.exists())
        # Concurrent default index.lock must remain untouched!
        self.assertTrue(default_lock.is_file())
        self.assertEqual(default_lock.read_bytes(), b"concurrent-default-index-lock")
        default_lock.unlink()

        # Follow-up commit against alternate-index succeeds cleanly.
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)
        ok = subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.root), "--ref", "D00 T01 §1",
             "-F", str(msg), "src/app.txt"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(alt_git("rev-parse", ok.stdout.strip()).stdout.strip(), self.head_sha())

    def test_in_process_fake_stderr_receives_distinct_non_utf8_commit_stderr_once_on_success_and_refusal(self):
        import io
        mod = load_module()
        real_commit = mod._run_git_commit

        class FakeStderr:
            def __init__(self):
                self.buffer = io.BytesIO()

            def write(self, s):
                self.buffer.write(s.encode("utf-8"))

            def flush(self):
                pass

        # 1. Success path: distinct non-UTF-8 marker in commit_proc.stderr reaches fake binary sink once.
        (self.root / "src/app.txt").write_text("v2-fake-stderr-ok\n", encoding="utf-8")
        msg_ok = self.write_msg("fix: fake stderr ok\n")
        ok_marker = b"\xfd-commit-stderr-ok\n"

        def inject_ok_stderr(cmd, commit_stderr, **kwargs):
            self.assertEqual(commit_stderr, subprocess.PIPE)
            done = real_commit(cmd, commit_stderr, **kwargs)
            return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr + ok_marker)

        sink_ok = FakeStderr()
        out_ok = io.StringIO()
        with mock.patch.object(mod, "_run_git_commit", side_effect=inject_ok_stderr), \
                mock.patch.object(mod.sys, "stderr", sink_ok), \
                mock.patch.object(mod.sys, "stdout", out_ok):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_ok), "src/app.txt"])
        self.assertEqual(code, 0)
        self.assertEqual(sink_ok.buffer.getvalue().count(ok_marker), 1)
        self.assertEqual(self.git("rev-parse", out_ok.getvalue().strip()).stdout.strip(), self.head_sha())

        # 2. Hook refusal path: distinct non-UTF-8 marker in commit_proc.stderr reaches fake binary sink once.
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                             encoding="utf-8")
        msg_fail = self.write_msg("todo: fake stderr refusal\n")
        fail_marker = b"\xfc-commit-stderr-fail\n"
        before_index = self.index_snapshot()
        before_head = self.head_sha()

        def inject_fail_stderr(cmd, commit_stderr, **kwargs):
            self.assertEqual(commit_stderr, subprocess.PIPE)
            done = real_commit(cmd, commit_stderr, **kwargs)
            return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr + fail_marker)

        sink_fail = FakeStderr()
        out_fail = io.StringIO()
        with mock.patch.object(mod, "_run_git_commit", side_effect=inject_fail_stderr), \
                mock.patch.object(mod.sys, "stderr", sink_fail), \
                mock.patch.object(mod.sys, "stdout", out_fail):
            code = mod.main(["--repo", str(self.root), "--ref", "D00 T01 §1", "-F", str(msg_fail),
                             "todo/00-workspace/TODO-01-a.md"])
        self.assertEqual(code, 1)
        self.assertEqual(out_fail.getvalue(), "")
        self.assertEqual(sink_fail.buffer.getvalue().count(fail_marker), 1)
        self.assertEqual(self.head_sha(), before_head)
        self.assertEqual(self.index_snapshot(), before_index)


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
