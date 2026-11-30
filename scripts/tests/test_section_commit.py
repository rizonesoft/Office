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
        return self.git("ls-files", "--stage").stdout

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
            self.assertIn("python scripts/section-commit.py", text, str(path))
            self.assertIn("- Planned:", text, str(path))
            self.assertIn("never read `HEAD` afterwards", text, str(path))
            self.assertIn("never from `HEAD` read afterwards", text, str(path))
            self.assertIn("one commit to a command", text, str(path))
        for path in review_files:
            text = path.read_text(encoding="utf-8")
            self.assertIn("python scripts/section-commit.py", text, str(path))
            self.assertIn("- Implemented:", text, str(path))
            self.assertIn("never `HEAD` read afterwards", text, str(path))
            self.assertIn("one commit to a command", text, str(path))


if __name__ == "__main__":
    unittest.main()
