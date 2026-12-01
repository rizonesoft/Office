# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for scripts/owner-digest.py: the owner's one weekly email (D00 T03 §35)."""
import base64
import datetime
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "lib"))
sys.path.insert(0, str(REPO / "scripts" / "tests"))
import todo_graph as tg  # noqa: E402  (the library sits beside the scripts, not on the path)
from test_todo_graph import FIXTURE_ACTION, todo_file  # noqa: E402  (the shared TODO fixtures)

SPEC = importlib.util.spec_from_file_location("owner_digest", REPO / "scripts" / "owner-digest.py")
digest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(digest)

TODAY = datetime.date(2026, 11, 16)
ACTION = FIXTURE_ACTION.split("**Owner action:** ", 1)[1].strip()


def waiting_file(rows, ident="alpha", name="TODO-01-a.md"):
    """A todo_file; its sections waiting on the owner carry the fixture's owner action (FIXTURE_ACTION)."""
    return todo_file(rows, ident=ident), name


class Tree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        (self.root / ".conclave" / "automations").mkdir(parents=True)
        (self.root / ".conclave/automations/alert.py").write_bytes((REPO / ".conclave/automations/alert.py").read_bytes())
        (self.root / "scripts/lib").mkdir(parents=True)
        (self.root / "scripts/lib/secret_store.py").write_bytes((REPO / "scripts/lib/secret_store.py").read_bytes())
        # The digest's second store of delivery evidence lives under the scratch folder: a private one per test.
        scratch = mock.patch.dict(os.environ, {"OFFICE_SCRATCH": str(self.root / "scratch")})
        scratch.start()
        self.addCleanup(scratch.stop)
        pause = mock.patch.object(digest, "MARK_PAUSE", 0)
        pause.start()
        self.addCleanup(pause.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text, name="TODO-01-a.md", domain="00-workspace"):
        folder = self.root / "todo" / domain
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
        index = folder / "INDEX.md"
        index.write_text((index.read_text(encoding="utf-8") if index.exists() else "# Index\n") + f"- {name}\n",
                         encoding="utf-8")
        top = self.root / "todo/TODO-00-INDEX.md"
        top.write_text((top.read_text(encoding="utf-8") if top.exists() else "# Index\n") + f"- {domain}/{name}\n",
                       encoding="utf-8")

    def rows(self):
        return tg.graph(self.root)


class Waiting(Tree):
    def test_a_waiting_section_is_listed_with_its_action_and_everything_behind_it(self):
        self.write(*waiting_file([(1, "Ask", 0, "owner-decision", "--"), (2, "Next", 0, "none", "§1"),
                                  (3, "Then", 0, "none", "§2")]))
        items = digest.waiting(self.rows())
        self.assertEqual([(i["ref"], i["behind"], i["needs"]) for i in items], [("D00 T01 §1", 2, ["owner-decision"])])
        self.assertEqual(items[0]["action"], ACTION)
        lines = "\n".join(digest.item_lines(items[0], self.root))
        self.assertIn("2 open sections wait behind it", lines)
        self.assertIn("To do: " + ACTION[:40], lines)

    def test_the_list_is_ordered_by_what_waits_behind_largest_first(self):
        self.write(*waiting_file([(1, "Small", 0, "operator", "--"), (2, "Big", 0, "third-party", "--"),
                                  (3, "A", 0, "none", "§2"), (4, "B", 0, "none", "§2"), (5, "C", 0, "none", "§1")]))
        self.assertEqual([i["ref"] for i in digest.waiting(self.rows())], ["D00 T01 §2", "D00 T01 §1"])

    def test_nothing_waiting_says_so(self):
        self.write(*waiting_file([(1, "A", 0, "none", "--")]))
        _, body, attachments = digest.compose(self.root, self.rows(), TODAY, ["CI: green for abc1234."], "Running")
        self.assertIn("Nothing is waiting on you.", body)
        self.assertEqual(attachments, [])


class Progress(unittest.TestCase):
    def test_only_receipts_dated_in_the_last_seven_days_are_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            rows = {}
            # Review round 3: the window reaches back to last Monday (11-09), a day before 11-10, and stops there.
            for n, date in ((1, "2026-11-16"), (2, "2026-11-09"), (3, "2026-11-08")):
                receipt = f"docs/reviews/r{n}.json"
                (root / receipt).parent.mkdir(parents=True, exist_ok=True)
                (root / receipt).write_text(json.dumps({"date": date}), encoding="utf-8")
                rows[f"D00 T01 §{n}"] = types.SimpleNamespace(done=True, receipt=receipt, ref=f"D00 T01 §{n}",
                                                               title=f"S{n}")
            rows["D00 T01 §4"] = types.SimpleNamespace(done=False, receipt="", ref="D00 T01 §4", title="Open")
            found = digest.verified_since(root, rows, TODAY)
        self.assertEqual([ref for ref, _, _ in found], ["D00 T01 §1", "D00 T01 §2"])


class RunState(Tree):
    def run_file(self, name, text):
        folder = self.root / "docs/phase-runs"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")

    def guard_with_life(self, transcript_age=None, guard_text=None):
        """A guard for session `s-1234567`, and that session's transcript `transcript_age` seconds old (or none)."""
        (self.root / "build").mkdir(exist_ok=True)
        (self.root / "build/claude-campaign-guard.json").write_text(guard_text or json.dumps(
            {"run_id": "abc", "phase": 2, "run_file": "docs/phase-runs/x.md", "session_id": "s-1234567",
             "job_created_at": "2026-11-12T01:00:00Z"}), encoding="utf-8")
        config = self.root / "claude-config"
        (config / "projects" / "P").mkdir(parents=True, exist_ok=True)
        if transcript_age is not None:
            path = config / "projects" / "P" / "s-1234567.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            when = time.time() - transcript_age
            os.utime(path, (when, when))
        return digest.run_state(self.root, config_dir=str(config))

    def test_a_guard_whose_session_shows_life_is_running(self):
        line = self.guard_with_life(transcript_age=60)
        self.assertTrue(line.startswith("Running: run abc, phase 2, docs/phase-runs/x.md (last sign of life "), line)

    def test_a_guard_whose_session_went_quiet_is_stalled(self):
        line = self.guard_with_life(transcript_age=5 * 3600)
        self.assertTrue(line.startswith("Stalled since "), line)
        self.assertIn("run abc, phase 2", line)
        (self.root / "claude-config" / "projects" / "P" / "s-1234567.jsonl").unlink()  # no sign of life at all
        self.assertTrue(self.guard_with_life().startswith("Stalled since 2026-11-12T01:00:00Z"))

    def test_a_malformed_guard_is_unknown(self):
        self.assertTrue(self.guard_with_life(guard_text="{nope").startswith("Unknown: the run guard cannot be read"))

    def test_each_ending_of_the_newest_run_file(self):
        cases = [("## Closeout run=abc\n", "Completed"),
                 ("PARKED 2026-11-11T00:00:00Z run=abc host-not-ready: session locked\n", "Parked: 2026-11-11"),
                 ("- 2026-11-10T22:56:41Z operator stop (said in session).\n", "Stopped by the operator"),
                 ("- nothing ended here\n", "Not running")]
        for text, expected in cases:
            with self.subTest(expected=expected):
                self.run_file("2026-11-11-phase-0.md", "# Phase run\n\n- 2026-11-11T01:00:00Z opened\n" + text)
                self.run_file("2026-11-10-phase-0.md", "- 2026-11-10T01:00:00Z opened\n## Closeout run=old\n")  # older
                self.assertTrue(digest.run_state(self.root).startswith(expected), digest.run_state(self.root))

    def test_the_operator_stop_as_the_real_run_file_records_it(self):
        recorded = (REPO / "docs/phase-runs/2026-11-11-phase-0.md").read_text(encoding="utf-8")
        self.run_file("2026-11-11-phase-0.md", recorded)
        self.assertTrue(digest.run_state(self.root).startswith("Stopped by the operator"))

    def test_a_later_suffix_is_newer(self):
        self.run_file("2026-11-11-phase-0.md", "- 2026-11-11T00:30:00Z opened\n## Closeout run=a\n")
        self.run_file("2026-11-11-phase-0-2.md", "PARKED 2026-11-11T01:00:00Z run=b ci-red: gates\n")
        self.assertTrue(digest.run_state(self.root).startswith("Parked"))

    def test_the_last_ending_wins(self):
        # Review round 1, finding 4: a phase closeout followed by the campaign's park read as Completed.
        self.run_file("2026-11-11-phase-0.md", "## Closeout run=a\n\nPARKED 2026-11-11T05:00:00Z run=a no ready row\n")
        self.assertTrue(digest.run_state(self.root).startswith("Parked"), digest.run_state(self.root))
        self.run_file("2026-11-11-phase-0.md", "PARKED 2026-11-11T05:00:00Z run=a x\n\n## Closeout run=b\n")
        self.assertTrue(digest.run_state(self.root).startswith("Completed"))

    def test_a_mention_of_an_operator_stop_in_prose_is_no_stop(self):
        # Review round 2, finding 2: the word anywhere in the file, a lesson or an audit line, read as a stop.
        self.run_file("2026-11-11-phase-0.md", "- 2026-11-11T01:00:00Z opened; the earlier run's operator stop named"
                      " the next row\n\n## Closeout run=a\n\n## Lessons\n\n- An operator stop is always honoured.\n")
        self.assertTrue(digest.run_state(self.root).startswith("Completed"), digest.run_state(self.root))

    def test_the_newest_run_file_is_the_one_last_written_by_the_run(self):
        # Review round 1, finding 5: 2026-11-11-phase-0-2.md sorted after 2026-11-11-phase-1.md, written later.
        self.run_file("2026-11-11-phase-0-2.md", "- 2026-11-11T03:00:00Z opened\n## Closeout run=a\n")
        self.run_file("2026-11-11-phase-1.md", "- 2026-11-11T04:00:00Z opened\nPARKED 2026-11-11T05:00:00Z run=b x\n")
        self.assertTrue(digest.run_state(self.root).startswith("Parked"), digest.run_state(self.root))

    def test_an_unreadable_run_file_names_no_full_path(self):
        # Review round 1, finding 2: the error text carried the absolute path of the file.
        (self.root / "build").mkdir()
        # The guard is read by campaign_guard.liveness now (D00 T07 §1), so it is made unreadable for real: a folder
        # where the file should be.
        (self.root / "build/claude-campaign-guard.json").mkdir()
        state = digest.run_state(self.root)
        self.assertTrue(state.startswith("Unknown: the run guard cannot be read (the guard file "
                                         "build/claude-campaign-guard.json does not parse"), state)
        self.assertNotIn(str(self.root), state)

    def test_an_unreadable_guard_is_unknown(self):
        (self.root / "build").mkdir()
        (self.root / "build/claude-campaign-guard.json").write_text("{not json", encoding="utf-8")
        self.assertTrue(digest.run_state(self.root).startswith("Unknown"))


class Ci(unittest.TestCase):
    def runner(self, code, out="", err="", raises=None):
        def run(argv, **kwargs):
            if raises:
                raise raises
            return subprocess.CompletedProcess(argv, code, out, err)
        return run

    def state(self, runner):
        with mock.patch.object(digest, "git", return_value="a" * 40):
            return digest.ci_state(REPO, runner)

    def test_green_red_pending_and_unknown(self):
        self.assertEqual(self.state(self.runner(0, "green aaaa")), ["CI: green for aaaaaaa."])
        red = self.state(self.runner(1, "red aaaa run 1\n  gates (failure): Run the tooling tests (failure)\n"))
        self.assertEqual(red[0], "CI: red for aaaaaaa.")
        self.assertIn("gates (failure)", red[1])
        self.assertEqual(self.state(self.runner(3, "pending aaaa")), ["CI: pending for aaaaaaa."])
        unknown = self.state(self.runner(2, "", "gh: not signed in\n"))
        self.assertTrue(unknown[0].startswith("CI: unknown for aaaaaaa"), unknown)

    def test_red_keeps_every_unsuccessful_job_the_producer_names(self):
        # Review round 1, finding 3: a cancelled or timed-out job was dropped.
        red = self.state(self.runner(1, "red aaaa run 1\n  gates (cancelled): Build (cancelled)\n"
                                        "  icons (timed_out): Render (timed_out)\n"))
        self.assertEqual(red, ["CI: red for aaaaaaa.", "  gates (cancelled): Build (cancelled)",
                               "  icons (timed_out): Render (timed_out)"])

    def test_a_git_that_hangs_is_unknown_ci_not_a_crash(self):
        # Review round 1, finding 1: git() raised out of ci_state.
        with mock.patch.object(digest.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 60)):
            self.assertEqual(digest.ci_state(REPO, self.runner(0)), ["CI: unknown (origin/main cannot be fetched)."])

    def test_long_ci_lines_are_wrapped_in_the_body(self):
        # Review round 1, finding 6.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            long = "CI: unknown for aaaaaaa (" + "the network said no " * 8 + ")."
            with mock.patch.object(digest, "totals", return_value=dict.fromkeys(
                    ("total", "verified", "ready", "blocked", "to_author"), 0)), \
                    mock.patch.object(digest, "waiting", return_value=[]), \
                    mock.patch.object(digest, "verified_since", return_value=[]):
                _, body, _ = digest.compose(root, {}, TODAY, [long], "Running")
        self.assertTrue(all(len(line) <= digest.WIDTH for line in body.splitlines()))
        self.assertIn("the network said no", body)

    def test_every_launch_opens_no_window(self):
        # Review round 4: run.py's convention is CREATE_NO_WINDOW on every nested launch of a task.
        flags = []

        def record(argv, **kwargs):
            flags.append(kwargs.get("creationflags"))
            return subprocess.CompletedProcess(argv, 0, "a" * 40, "")
        with mock.patch.object(digest.subprocess, "run", record):
            digest.ci_state(REPO, record)
        self.assertEqual(len(flags), 3)  # git fetch, git rev-parse, ci-status.py
        self.assertEqual(set(flags), {digest.NO_WINDOW})

    def test_an_unreachable_runner_or_ref_never_stops_the_email(self):
        self.assertTrue(self.state(self.runner(0, raises=subprocess.TimeoutExpired("ci", 300)))[0].startswith(
            "CI: unknown"))
        with mock.patch.object(digest, "git", return_value=None):
            self.assertEqual(digest.ci_state(REPO, self.runner(0)), ["CI: unknown (origin/main cannot be fetched)."])


class Size(Tree):
    def many(self, count):
        for f in range(count // 50):
            rows = [(n, f"Ask {f}-{n}", 0, "owner-decision", "--") for n in range(1, 51)]
            self.write(*waiting_file(rows, ident=f"file-{f:02d}", name=f"TODO-{f + 1:02d}-f.md"))

    # D00 T07 §2: a long week of stamps.

    def stamps(self, count, long_titles=False):
        title = ("A section whose title is long enough to wrap onto a second line of the body when it is shown in "
                 "the digest") if long_titles else "Short"
        return [(f"D09 T01 §{n}", f"{title} {n}", TODAY - datetime.timedelta(days=n % 7)) for n in range(1, count + 1)]

    def composed(self, built, notices=(), unconfirmed=()):
        with mock.patch.object(digest, "verified_since", return_value=built):
            return digest.compose(self.root, self.rows(), TODAY, ["CI: green for abc1234."], "Running",
                                  notices=notices, unconfirmed=unconfirmed)

    def check_limits(self, body):
        lines = body.splitlines()
        self.assertLessEqual(len(lines), digest.BODY_LINES)
        self.assertTrue(all(len(line) <= digest.WIDTH for line in lines), max(lines, key=len))
        self.assertEqual(lines[2], "Running")
        self.assertTrue(lines[3].startswith("CI: "))
        self.assertTrue(lines[4].startswith("Plan: "))
        return lines

    def shown_and_said(self, body, prefix, noun):
        shown = sum(1 for line in body.splitlines() if line.startswith(prefix))
        said = re.search(rf"\.\.\. and (\d+) more {noun}", " ".join(body.splitlines()))
        return shown, int(said[1]) if said else 0

    def test_a_long_progress_list_alone_goes_in_its_own_attachment(self):
        self.write(*waiting_file([(1, "Ask", 0, "owner-decision", "--")]))
        _, body, attachments = self.composed(self.stamps(130))
        lines = self.check_limits(body)
        self.assertEqual([name for name, _ in attachments], [digest.PROGRESS_ATTACHMENT])
        self.assertEqual(attachments[0][1].count("\n- D09 T01 §"), 130)
        self.assertIn("Waiting on you (1):", body)  # the waiting list is whole in the body and not attached
        shown, said = self.shown_and_said(body, "- D09 T01 §", "verified sections this week")
        self.assertEqual(shown + said, 130)
        self.assertGreater(shown, 0)
        self.assertTrue(lines[-1].endswith(f"{digest.PROGRESS_ATTACHMENT}."), lines[-1])

    def test_both_lists_overflowing_go_in_their_attachments(self):
        self.many(300)
        _, body, attachments = self.composed(self.stamps(130))
        lines = self.check_limits(body)
        self.assertEqual([name for name, _ in attachments], [digest.ATTACHMENT, digest.PROGRESS_ATTACHMENT])
        self.assertEqual(attachments[0][1].count("To do: "), 300)
        self.assertEqual(attachments[1][1].count("\n- D09 T01 §"), 130)
        shown, said = self.shown_and_said(body, "- D09 T01 §", "verified sections this week")
        self.assertEqual(shown + said, 130)
        self.assertGreaterEqual(shown, 1)
        waited, more = self.shown_and_said(body, "- D00 T", "waiting on you")
        self.assertEqual(waited + more, 300)
        self.assertIn(digest.ATTACHMENT, lines[-1] + lines[-2])
        self.assertIn(digest.PROGRESS_ATTACHMENT, lines[-1] + lines[-2])

    def test_a_wrapped_entry_is_shown_whole_or_not_at_all(self):
        self.write(*waiting_file([(1, "Ask", 0, "owner-decision", "--")]))
        _, body, _ = self.composed(self.stamps(130, long_titles=True))
        lines = self.check_limits(body)
        starts = [i for i, line in enumerate(lines) if line.startswith("- D09 T01 §")]
        for i in starts:  # every shown entry has its second line right after it
            self.assertTrue(lines[i + 1].startswith("shown in the digest "), lines[i:i + 2])
        shown, said = self.shown_and_said(body, "- D09 T01 §", "verified sections this week")
        self.assertEqual(shown + said, 130)

    def test_notices_keep_their_room_beside_two_overflowing_lists(self):
        self.many(300)
        notices = [{"at": f"2026-11-1{n % 6}T00:00:00Z", "sender": "office-task", "subject": f"Notice {n}",
                    "body": f"Body {n}"} for n in range(20)]
        unconfirmed = [{"at": "2026-11-02T00:00:00Z", "sender": "office-task", "subject": "Old", "body": "Old body",
                        "claimed": {"at": "2026-11-09T07:00:00Z"}}]
        _, body, attachments = self.composed(self.stamps(130), notices=notices, unconfirmed=unconfirmed)
        lines = self.check_limits(body)
        self.assertIn("Notices since the last digest (20):", body)
        self.assertIn("could not be confirmed delivered", body)
        self.assertEqual([name for name, _ in attachments],
                         [digest.ATTACHMENT, digest.PROGRESS_ATTACHMENT, digest.NOTICES_ATTACHMENT])
        joined = " ".join(lines)
        for name in (digest.ATTACHMENT, digest.PROGRESS_ATTACHMENT, digest.NOTICES_ATTACHMENT):
            self.assertIn(name, joined)
        self.assertEqual(attachments[2][1].count("Body "), 20)
        self.assertIn("Old body", attachments[2][1])

    def test_an_unreadable_queue_keeps_its_line_when_both_lists_overflow(self):
        self.many(300)
        _, body, _ = self.composed(self.stamps(130), notices="permission denied")
        self.check_limits(body)
        self.assertIn("Notices: the queue could not be read", body)

    def test_a_long_waiting_list_is_cut_in_the_body_and_whole_in_the_attachment(self):
        self.many(300)
        _, body, attachments = digest.compose(self.root, self.rows(), TODAY, ["CI: green for abc1234."], "Running")
        lines = body.splitlines()
        self.assertLessEqual(len(lines), digest.BODY_LINES)
        self.assertTrue(all(len(line) <= digest.WIDTH for line in lines))
        self.assertIn(f"in the attached {digest.ATTACHMENT}", body)
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0][0], digest.ATTACHMENT)
        self.assertEqual(attachments[0][1].count("\n- D00 T"), 300)
        self.assertEqual(attachments[0][1].count("To do: "), 300)
        self.assertEqual(lines[2], "Running")  # the run state, CI and totals stay at the top
        self.assertTrue(lines[3].startswith("CI: "))
        # Review round 2, finding 3: the attachment's pointer is the body's last line.
        self.assertIn(f"in the attached {digest.ATTACHMENT}", " ".join(lines[-2:]))
        self.assertTrue(lines[-1].endswith(f"{digest.ATTACHMENT}."), lines[-1])

    def test_a_remote_that_cannot_be_fetched_is_unknown_ci(self):
        # Review round 2, finding 1: the cached origin/main was checked, which may be a week old.
        calls = []

        def fake_git(root, *args):
            calls.append(args)
            return None if args[0] == "fetch" else "a" * 40
        with mock.patch.object(digest, "git", fake_git):
            self.assertEqual(digest.ci_state(self.root, lambda *a, **k: None),
                             ["CI: unknown (origin/main cannot be fetched)."])
        self.assertEqual(calls[0][:2], ("fetch", "--quiet"))

    def test_every_kind_of_absolute_path_is_kept_out_of_the_email(self):
        # Review rounds 1 and 5: paths reached the email from a run-file error and from gh's error via ci-status.py.
        root = pathlib.Path(r"D:\Office")
        cases = [
            (r"CI: unknown (gh: cannot read C:\Users\Owner\AppData\Roaming\GitHub CLI\config.yml).",
             "CI: unknown (gh: cannot read <path outside the repository>)."),
            (r"read \\?\C:\Users\me\x.txt, then stopped", "read <path outside the repository>, then stopped"),
            (r"share \\server\share\folder\f.txt", "share <path outside the repository>"),
            ("mounts /home/me/x and /mnt/r/scratch", "mounts <path outside the repository>"),
            (r"inside D:\Office\build\x.json here", r"inside build\x.json here"),
            ("inside D:/Office/build/x.json here", "inside build/x.json here"),
            # Review round 7: a sibling sharing the prefix, and a climb out of the tree, are paths outside.
            (r"backup D:\Office-backup\private\config.yml", "backup <path outside the repository>"),
            (r"climb D:\Office\..\Private\config.yml", "climb <path outside the repository>"),
            (r"climb D:\Office\build\..\..\Private\x", "climb <path outside the repository>"),
            (r"stays D:\Office\build\..\docs\x.md", r"stays build\..\docs\x.md"),
            ("relative scripts/owner-digest.py and docs/x.md stay", "relative scripts/owner-digest.py and docs/x.md stay"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(digest.without_paths(text, root), expected)

    def test_a_path_in_any_part_of_the_email_is_removed(self):
        self.many(50)
        leaked = r"CI: unknown for aaaaaaa (gh: open C:\Users\Owner\AppData\Roaming\GitHub CLI\config.yml)."
        _, body, _ = digest.compose(self.root, self.rows(), TODAY, [leaked], r"Unknown: D:\Secret\run.md")
        self.assertNotIn("Owner", body)
        self.assertNotIn("Secret", body)
        self.assertIn("<path outside the repository>", body)

    def test_a_long_path_is_cleared_before_it_is_wrapped_and_lines_stay_in_width(self):
        # Review round 6: the guard ran on wrapped lines, so a long path's continuation and a placeholder longer than
        # a short path both slipped through.
        self.many(50)
        long = (r"CI: unknown for aaaaaaa (gh: cannot read "
                r"C:\Users\Owner\AppData\Roaming\GitHub CLI\profiles\work-account\config.yml).")
        short = "x" * 71 + r" C:\a."
        _, body, attachments = digest.compose(self.root, self.rows(), TODAY, [long, short], "Running")
        for text in (body, *(t for _, t in attachments)):
            self.assertNotIn("work-account", text)
            self.assertNotIn("Owner", text)
        self.assertTrue(all(len(line) <= digest.WIDTH for line in body.splitlines()))

    def test_no_line_names_a_path_outside_the_repository(self):
        self.many(50)
        _, body, attachments = digest.compose(self.root, self.rows(), TODAY, ["CI: green for abc1234."], "Running")
        for text in (body, *(t for _, t in attachments)):
            self.assertIsNone(re.search(r"[A-Za-z]:\\|/mnt/|/home/|\\Users\\", text))


class Send(Tree):
    def setUp(self):
        super().setUp()
        self.write(*waiting_file([(1, "Ask", 0, "operator", "--")]))

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    activity = None  # SMTP2GO's activity log as the fake serves it: a list of events, or an exception to raise

    def run_main(self, argv, opener=None, attach=False, today=TODAY, now=None, sent=None):
        requests = []
        self.searches = getattr(self, "searches", [])

        def capture(request, timeout=None):
            if request.full_url.endswith("/activity/search"):  # the delivery evidence (D00 T03 §53)
                self.searches.append(json.loads(request.data.decode()))
                if isinstance(self.activity, Exception):
                    raise self.activity
                return self.Response(json.dumps({"data": {"events": self.activity or []}}).encode())
            requests.append(json.loads(request.data.decode()))
            return self.Response(json.dumps({"data": {"succeeded": 1, "failed": 0, "email_id": "e1"}}).encode())

        out = io.StringIO()
        with mock.patch.object(digest, "ci_state", return_value=["CI: green for abc1234."]), \
                mock.patch.object(digest, "run_state", return_value="Running"), \
                mock.patch.object(digest, "task_state", return_value=getattr(self, "task_lines", [])), redirect_stdout(out):
            alert = digest.load_alert(self.root)

            def no_network(*a, **kw):
                raise AssertionError("a test reached the network")
            with mock.patch.object(digest, "load_alert", return_value=alert), \
                    mock.patch.object(alert, "key", return_value="k"), \
                    mock.patch.object(alert.urllib.request, "urlopen", no_network):
                if attach:
                    real = digest.compose
                    with mock.patch.object(digest, "compose",
                                           side_effect=lambda *a, **kw: (*real(*a, **kw)[:2],
                                                                   [("waiting-on-you.txt", "the whole list\n")])):
                        code = digest.main(argv, root=self.root, today=today, opener=opener or capture,
                                           now=now, sent=sent)
                else:
                    code = digest.main(argv, root=self.root, today=today, opener=opener or capture,
                                       now=now, sent=sent)
        return code, out.getvalue(), requests

    def test_dry_run_prints_the_email_and_sends_nothing(self):
        code, out, requests = self.run_main(["--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(requests, [])
        self.assertIn("Subject: Office weekly: 1 waiting on you", out)
        self.assertIn("D00 T01 §1 Ask [operator]", out)

    def test_a_send_is_one_request_with_the_digest_as_its_body(self):
        code, out, requests = self.run_main([])
        self.assertEqual(code, 0, out)
        self.assertEqual(len(requests), 1)
        self.assertIn("D00 T01 §1 Ask [operator]", requests[0]["text_body"])
        self.assertNotIn("attachments", requests[0])

    def test_an_overflowing_list_is_sent_as_an_attachment(self):
        code, _, requests = self.run_main([], attach=True)
        self.assertEqual(code, 0)
        attached = requests[0]["attachments"]
        self.assertEqual([(a["filename"], a["mimetype"]) for a in attached], [("waiting-on-you.txt", "text/plain")])
        self.assertEqual(base64.b64decode(attached[0]["fileblob"]).decode(), "the whole list\n")

    def test_a_refused_send_exits_1(self):
        def refuse(request, timeout=None):
            return self.Response(json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode())
        code, _, _ = self.run_main([], opener=refuse)
        self.assertEqual(code, 1)


class Delivery(Send):
    """D00 T07 §3: the digest's delivery record, the retry, and the lock."""

    mode = "ok"  # what the fake does with a send: ok, refuse, http-error, unresolved, refused-connection, reset

    def setUp(self):
        super().setUp()
        self.sends = []
        self.activity = []

    def opener(self, request, timeout=None):
        import socket
        import urllib.error
        if request.full_url.endswith("/activity/search"):
            if isinstance(self.activity, Exception):
                raise self.activity
            return self.Response(json.dumps({"data": {"events": self.activity}}).encode())
        message = json.loads(request.data.decode())
        mode = self.mode
        if mode == "unresolved":
            raise urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
        if mode == "refused-connection":
            raise urllib.error.URLError(ConnectionRefusedError(10061, "refused"))
        if mode == "http-error":
            raise urllib.error.HTTPError(request.full_url, 503, "busy", {}, None)
        self.sends.append(message)  # the request reached SMTP2GO
        if mode == "reset":  # accepted, then the connection drops before the answer
            raise ConnectionResetError(10054, "reset by peer")
        if mode == "timeout":
            raise TimeoutError("timed out")
        if mode == "refuse":
            return self.Response(json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode())
        return self.Response(json.dumps({"data": {"succeeded": 1, "failed": 0, "email_id": "e1"}}).encode())

    def go(self, *argv, today=TODAY):
        code, out, _ = self.run_main(list(argv), opener=self.opener, today=today)
        return code, out

    def state(self):
        return json.loads((self.root / "build/automations/owner-digest.json").read_text(encoding="utf-8"))

    def put(self, state):
        path = self.root / "build/automations/owner-digest.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        full = {"delivered": None, "attempt": None, "open": [], "missed_from": None, "unconfirmed": [], "tries": {},
                "due": False}
        full.update(state)
        path.write_text(json.dumps(full), encoding="utf-8")

    def ago(self, **delta):
        moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**delta)
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")

    def attempt(self, stage, age, start="2026-11-09", end="2026-11-16", subject="Office weekly: x (abcd1234)"):
        return {"token": "abcd1234", "subject": subject, "start": start, "end": end, "at": self.ago(**age),
                "stage": stage}

    def since_line(self, message):
        return re.search(r"Verified since (\d{4}-\d\d-\d\d)|Nothing was verified since (\d{4}-\d\d-\d\d)",
                         message["text_body"]).group(0)

    # Gap 1: only a refusal or a failure before sending is definite.

    def test_a_dropped_connection_after_the_request_is_unsure_and_never_resent(self):
        self.mode = "reset"
        self.assertEqual(self.go()[0], 1)
        self.assertEqual(self.state()["attempt"]["stage"], "unsure")
        self.assertEqual(len(self.sends), 1)
        self.mode = "ok"
        self.assertEqual(self.go("--retry")[0], 0)
        self.assertEqual(len(self.sends), 1, "an unsure period was sent again")
        self.assertEqual(self.state()["attempt"]["stage"], "unsure")

    def test_each_definite_failure_is_failed_and_each_other_error_unsure(self):
        for mode, stage in (("refuse", "failed"), ("http-error", "failed"), ("unresolved", "failed"),
                            ("refused-connection", "failed"), ("reset", "unsure"), ("timeout", "unsure")):
            with self.subTest(mode):
                (self.root / "build/automations/owner-digest.json").unlink(missing_ok=True)
                self.mode = mode
                self.assertEqual(self.go()[0], 1)
                self.assertEqual(self.state()["attempt"]["stage"], stage)

    # Gap 2: the attempt is recorded before the send; an interruption is settled by the log.

    def test_a_pre_send_record_that_cannot_be_written_sends_nothing(self):
        with mock.patch.object(digest.digest_state, "save", side_effect=OSError(28, "disk full")):
            code, out = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(self.sends, [])

    def test_a_kill_after_the_send_is_settled_by_the_log_with_no_second_send(self):
        for notices in (0, 1):
            with self.subTest(notices=notices):
                (self.root / "build/automations/owner-digest.json").unlink(missing_ok=True)
                self.sends.clear()
                if notices:
                    Notices.queue(self, 1)
                real = digest.digest_state.save
                calls = []

                def second_fails(root, state):
                    calls.append(1)
                    if len(calls) == 3:  # after the owed mark and the attempt: the write after the send dies
                        raise OSError(5, "killed")
                    return real(root, state)
                with mock.patch.object(digest.digest_state, "save", side_effect=second_fails):
                    self.go()
                self.assertEqual(len(self.sends), 1, "the send itself went out")
                self.assertEqual(self.state()["attempt"]["stage"], "sending")
                self.activity = [{"event": "delivered", "email_id": "e1", "subject": self.sends[0]["subject"]}]
                self.assertEqual(self.go("--retry")[0], 0)
                self.assertEqual(len(self.sends), 1)
                self.assertIsNone(self.state()["attempt"])
                self.assertTrue(self.state()["delivered"]["confirmed"])
                self.assertEqual(self.state()["delivered"]["email_id"], "e1")  # SMTP2GO's id, read from its log

    # Gap 3: every log outcome, by the rules of D00 T03 §53.

    def test_each_log_outcome_settles_as_the_rules_say(self):
        subject = "Office weekly: x (abcd1234)"
        cases = [  # (events or exception, age, stage after, sent again by the retry)
            ([{"event": "delivered", "email_id": "e", "subject": subject}], {"hours": 2}, None, False),
            ([{"event": "hard-bounced", "email_id": "e", "subject": subject}], {"hours": 2}, "sent", True),
            ([], {"minutes": 5}, "unsure", False),
            ([], {"hours": 2}, "sent", True),
            ([{"event": "processed", "email_id": "e", "subject": subject}], {"hours": 2}, "unsure", False),
            (OSError("down"), {"hours": 2}, "unsure", False),
            (OSError("history gone"), {"days": 6}, None, False),
            ([], {"days": 7}, None, False),  # round 1: past the log's history an absence proves nothing
        ]
        for events, age, stage, resent in cases:
            with self.subTest(events=str(events)[:40], age=age):
                self.sends.clear()
                self.put({"attempt": self.attempt("unsure", age, subject=subject)})
                self.activity = events
                self.assertEqual(self.go("--retry")[0], 0)
                self.assertEqual(bool(self.sends), resent)
                now = self.state()["attempt"]
                if stage is None:
                    self.assertIsNone(now)
                elif stage == "sent":  # failed, so the retry sent its period again, and that one was delivered
                    self.assertIsNone(now)
                    self.assertNotEqual(self.state()["delivered"]["token"], "abcd1234")
                    self.assertEqual(self.state()["delivered"]["start"], "2026-11-09")
                else:
                    self.assertEqual(now["stage"], stage)
        self.assertFalse(self.state()["delivered"]["confirmed"])  # the expired one is counted, unconfirmed

    def test_an_expired_attempt_is_named_in_the_next_digest(self):
        # Last week's digest, six days ago: its period ended then, not today.
        self.put({"attempt": self.attempt("unsure", {"days": 6}, start="2026-11-03", end="2026-11-10")})
        self.activity = OSError("history gone")
        self.go()
        self.assertIn("could not be confirmed delivered", " ".join(self.sends[-1]["text_body"].split()))

    # Gap 4: one digest run at a time.

    def test_a_run_finding_the_lock_held_sends_nothing(self):
        lock = digest.digest_state.Lock(self.root)
        self.assertTrue(lock.acquire())
        try:
            code, out = self.go()
        finally:
            lock.release()
        self.assertEqual((code, self.sends), (0, []))
        self.assertIn("another digest run holds the lock", out)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.sends), 1)

    def test_a_weekly_run_and_a_retry_together_send_once(self):
        import threading
        self.mode = "refuse"
        self.go()  # a failed digest, so both runs below would send
        self.mode = "ok"
        self.sends.clear()
        started = threading.Barrier(2)
        codes = []
        real_load = digest.digest_state.load

        def slow_load(root):
            state = real_load(root)
            import time as _time
            _time.sleep(0.5)  # hold the lock long enough for the other run to meet it
            return state

        def run(argv):
            started.wait()
            codes.append(digest.main(argv, root=self.root, today=TODAY, opener=self.opener))
        with mock.patch.object(digest, "ci_state", return_value=["CI: green."]), \
                mock.patch.object(digest, "run_state", return_value="Running"), \
                mock.patch.object(digest, "task_state", return_value=getattr(self, "task_lines", [])), \
                mock.patch.object(digest.digest_state, "load", side_effect=slow_load), redirect_stdout(io.StringIO()):
            alert = digest.load_alert(self.root)
            with mock.patch.object(digest, "load_alert", return_value=alert), \
                    mock.patch.object(alert, "key", return_value="k"):
                threads = [threading.Thread(target=run, args=(a,)) for a in ([], ["--retry"])]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(30)
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(sorted(codes), [0, 0])

    # Gap 5: the period.

    def test_the_first_period_and_its_start_through_two_failures(self):
        self.mode = "refuse"
        self.go()
        self.go(today=TODAY + datetime.timedelta(days=1))
        self.mode = "ok"
        self.go("--retry", today=TODAY + datetime.timedelta(days=2))
        first = (TODAY - datetime.timedelta(days=7)).isoformat()
        self.assertTrue(all(f"since {first}" in self.since_line(m) for m in self.sends), [self.since_line(m) for m in self.sends])
        self.assertEqual(self.state()["delivered"]["start"], first)

    def test_a_failed_week_is_reported_with_the_next_one(self):
        # The section's first promise: week one's send fails, and week two's digest covers both weeks.
        week = datetime.timedelta(days=7)
        for name, day in (("one.json", TODAY - datetime.timedelta(days=3)), ("two.json", TODAY + datetime.timedelta(days=4))):
            (self.root / name).write_text(json.dumps({"date": day.isoformat()}), encoding="utf-8")
        rows = {"a": types.SimpleNamespace(done=True, receipt="one.json", ref="D00 T09 §1", title="Built in week one"),
                "b": types.SimpleNamespace(done=True, receipt="two.json", ref="D00 T09 §2", title="Built in week two")}
        real = digest.verified_since
        with mock.patch.object(digest, "verified_since",
                               side_effect=lambda root, _rows, today, since=None: real(root, rows, today, since)):
            self.mode = "refuse"
            self.assertEqual(self.go()[0], 1)  # week one: refused
            self.mode = "ok"
            self.assertEqual(self.go(today=TODAY + week)[0], 0)  # week two: delivered
            body = self.sends[-1]["text_body"]
            self.assertIn("D00 T09 §1 Built in week one", body)
            self.assertIn("D00 T09 §2 Built in week two", body)
            self.assertIn(f"since {(TODAY - week).isoformat()}", self.since_line(self.sends[-1]))
            self.assertEqual(self.go(today=TODAY + 2 * week)[0], 0)  # week three: only what is new since week two
            self.assertNotIn("Built in week one", self.sends[-1]["text_body"])
        self.assertEqual(self.state()["delivered"]["start"], (TODAY + week).isoformat())
    def test_after_a_delivery_the_next_week_starts_on_its_last_day(self):
        self.go()
        next_week = TODAY + datetime.timedelta(days=7)
        self.go(today=next_week)
        self.assertIn(f"since {TODAY.isoformat()}", self.since_line(self.sends[1]))

    def test_a_section_stamped_on_the_boundary_day_is_reported(self):
        # A receipt holds only its date, so the day a delivered period ended is inside the next one.
        (self.root / "r.json").write_text(json.dumps({"date": TODAY.isoformat()}), encoding="utf-8")
        row = types.SimpleNamespace(done=True, receipt="r.json", ref="D00 T09 §9", title="Stamped on the boundary")
        self.put({"delivered": {"start": "2026-11-09", "end": TODAY.isoformat(), "token": "t", "email_id": "e",
                                "at": "2026-11-16T07:00:00Z", "confirmed": True}})
        real = digest.verified_since
        with mock.patch.object(digest, "verified_since",
                               side_effect=lambda root, rows, today, since=None: real(root, {"x": row}, today, since)):
            self.go(today=TODAY + datetime.timedelta(days=7))
        self.assertIn("D00 T09 §9 Stamped on the boundary", self.sends[0]["text_body"])
        self.assertEqual(real(self.root, {"x": row}, TODAY + datetime.timedelta(days=7),
                              TODAY + datetime.timedelta(days=1)), [])  # the day after the boundary leaves it out

    def test_a_weekly_run_that_fails_before_its_send_is_sent_by_the_retry(self):
        # Round 1: the notices could not be claimed, so nothing was recorded and the retry saw nothing to do.
        self.go()
        Notices.queue(self, 1)
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "claim_notices", side_effect=alert.Refused("the queue is locked")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code, _, _ = self.run_main([], opener=self.opener, today=TODAY + datetime.timedelta(days=7))
        self.assertEqual((code, len(self.sends)), (1, 1))
        self.assertTrue(self.state()["due"])
        self.assertEqual(self.go("--retry", today=TODAY + datetime.timedelta(days=7))[0], 0)
        self.assertEqual(len(self.sends), 2)
        self.assertFalse(self.state()["due"])

    def test_an_older_attempt_that_expires_is_named_by_its_own_date(self):
        # Round 1: the latest, confirmed delivery was questioned instead of the older digest that expired.
        old = self.attempt("unsure", {"days": 6}, start="2026-11-02", end="2026-11-09")
        self.put({"open": [old], "delivered": {"start": "2026-11-09", "end": "2026-11-16", "token": "t",
                                               "email_id": "e", "at": self.ago(days=1), "confirmed": True}})
        self.activity = OSError("history gone")
        self.go(today=TODAY + datetime.timedelta(days=7))
        body = " ".join(self.sends[0]["text_body"].split())
        self.assertIn(f"The digest of {old['at'][:10]} could not be confirmed delivered", body)
        self.assertIn("covering 2026-11-02 to 2026-11-09", body)
        self.assertTrue(self.state()["delivered"]["confirmed"])
        self.assertEqual(self.state()["unconfirmed"], [])  # named in a delivered digest, so not again
        self.go(today=TODAY + datetime.timedelta(days=14))
        self.assertNotIn("could not be confirmed delivered", self.sends[1]["text_body"])
    def test_an_unsure_period_is_not_sent_again_and_a_missed_one_is(self):
        self.put({"attempt": self.attempt("unsure", {"minutes": 5}, start="2026-11-02", end="2026-11-09")})
        self.activity = []
        self.go()  # the weekly run: the unsure attempt is set aside, the digest starts after it
        self.assertIn("since 2026-11-09", self.since_line(self.sends[0]))
        self.assertEqual(len(self.state()["open"]), 1)
        state = self.state()
        state["open"][0]["at"] = self.ago(hours=3)  # the log still shows nothing, now past the lag
        self.put(state)
        self.go("--retry", today=TODAY + datetime.timedelta(days=1))
        self.assertEqual(self.state()["open"], [])
        self.assertIn("since 2026-11-02", self.since_line(self.sends[-1]))  # reached back to the missed period
        self.assertIsNone(self.state()["missed_from"])

    def test_a_missing_state_is_a_first_run_and_a_broken_one_sends_nothing(self):
        self.assertEqual(self.go()[0], 0)
        path = self.root / "build/automations/owner-digest.json"
        for broken in ("{not json", json.dumps({"delivered": None})):
            with self.subTest(broken[:12]):
                path.write_text(broken, encoding="utf-8")
                self.sends.clear()
                self.assertEqual(self.go()[0], 2)
                self.assertEqual(self.sends, [])
        path.unlink()
        path.mkdir()  # unreadable: a folder where the file should be
        self.assertEqual(self.go()[0], 2)
        self.assertEqual(self.sends, [])

    # Gap 6: the retry limit, its persistence, the next day, and the trigger.

    def test_four_sends_a_day_and_the_fifth_waits_for_tomorrow(self):
        self.mode = "refuse"
        for _ in range(4):
            self.go("--retry") if self.sends else self.go()
        self.assertEqual(len(self.sends), 4)
        code, out = self.go("--retry")  # a fresh process reads the count from the file
        self.assertEqual((code, len(self.sends)), (0, 4))
        self.assertIn("4 sends today already", out)
        self.go("--retry", today=TODAY + datetime.timedelta(days=1))
        self.assertEqual(len(self.sends), 5)

    def test_a_retry_with_nothing_failed_sends_and_changes_nothing(self):
        self.go()
        path = self.root / "build/automations/owner-digest.json"
        before = path.read_bytes()
        self.assertEqual(self.go("--retry")[0], 0)
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(path.read_bytes(), before)

    def test_the_retry_task_is_the_logon_trigger_every_six_hours(self):
        spec = importlib.util.spec_from_file_location("run_for_digest", REPO / ".conclave/automations/run.py")
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        task = run.load_tasks(str(REPO / ".conclave/automations/tasks.json"))["office-owner-digest-retry"]
        self.assertEqual(task["trigger"], {"at_logon_delay_minutes": 5, "every_minutes": 360})
        self.assertEqual(task["command"], ["python", "scripts/owner-digest.py", "--retry"])


class ScheduledTasks(Send):
    """D00 T07 §4: the digest asks Task Scheduler itself which task failed to start."""

    def setUp(self):
        super().setUp()
        (self.root / ".conclave/automations/tasks.json").write_text(json.dumps({
            "schema_version": 1, "folder": "\\Office\\",
            "tasks": [{"name": name} for name in ("office-owner-digest", "office-python-pin", "office-pr-merge")]}),
            encoding="utf-8")

    def asked(self, rows=None, code=0, stdout=None, error=None):
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            if error:
                raise error
            return types.SimpleNamespace(returncode=code, stdout=json.dumps(rows) if stdout is None else stdout, stderr="")
        return digest.task_state(self.root, runner), calls

    def row(self, name, result, last="2026-11-09"):
        return {"name": name, "result": result, "last": last}

    def test_a_failed_launch_with_no_runner_log_is_named_with_its_code_and_day(self):
        lines, calls = self.asked([self.row("office-owner-digest", 0x41301), self.row("office-python-pin", 0x8007010B),
                                   self.row("office-pr-merge", 0)])
        self.assertEqual(lines, ["Scheduled tasks: office-python-pin last ended with 0x8007010B on 2026-11-09; a result "
                                 "like this with no log under build/automations means it never reached its runner."])
        self.assertFalse((self.root / "build" / "automations").exists())  # no task log was read to know it
        argv, kwargs = calls[0]
        self.assertEqual(argv[:4], ["pwsh", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertIn("Where-Object TaskPath -eq '\\Office\\'", argv[4])
        self.assertEqual(kwargs["timeout"], digest.TASK_SECONDS)

    def test_running_ready_never_run_and_queued_are_not_failures(self):
        for status in (0x0, 0x41300, 0x41301, 0x41302, 0x41303, 0x41325):
            with self.subTest(hex(status)):
                rows = [self.row(name, status) for name in ("office-owner-digest", "office-python-pin", "office-pr-merge")]
                self.assertEqual(self.asked(rows)[0], [])
        self.assertNotIn(0x8007010B, digest.TASK_FINE)
        self.assertEqual(len(self.asked([self.row("office-owner-digest", 1), self.row("office-python-pin", 0x800710E0),
                                         self.row("office-pr-merge", 0)])[0]), 2)

    def test_a_listed_task_the_scheduler_does_not_hold_is_not_installed(self):
        lines, _ = self.asked([self.row("office-owner-digest", 0), self.row("office-pr-merge", 0),
                               self.row("some-other-task", 0x8007010B)])  # a task tasks.json does not list is not ours
        self.assertEqual(lines, ["Scheduled tasks: office-python-pin is listed in tasks.json and is not installed; run "
                                 ".conclave/automations/install.ps1."])

    def test_a_query_that_fails_or_cannot_be_read_is_unknown(self):
        cases = [(dict(code=1, stdout=""), "the Task Scheduler query exited 1"),
                 (dict(stdout="not json"), "the Task Scheduler query's answer cannot be read"),
                 (dict(stdout='[{"name": "x"}]'), "the Task Scheduler query's answer cannot be read"),
                 (dict(error=FileNotFoundError(2, "no pwsh")), "Task Scheduler could not be asked: FileNotFoundError"),
                 (dict(error=subprocess.TimeoutExpired("pwsh", 60)), "Task Scheduler could not be asked: TimeoutExpired")]
        for kwargs, fragment in cases:
            with self.subTest(fragment):
                lines, _ = self.asked(**kwargs)
                self.assertEqual(lines, [f"Scheduled tasks: unknown ({fragment})."])
        (self.root / ".conclave/automations/tasks.json").write_text("{", encoding="utf-8")
        self.assertTrue(self.asked([])[0][0].startswith("Scheduled tasks: unknown (tasks.json cannot be read"))

    def test_the_lines_are_in_the_digest_and_an_unknown_state_still_sends_it(self):
        self.task_lines = ["Scheduled tasks: office-python-pin last ended with 0x8007010B on 2026-11-09; a result like "
                           "this with no log under build/automations means it never reached its runner."]
        code, _, requests = self.run_main([])
        self.assertEqual(code, 0)
        body = " ".join(requests[0]["text_body"].split())
        self.assertIn("office-python-pin last ended with 0x8007010B on 2026-11-09", body)
        self.assertLess(requests[0]["text_body"].index("Scheduled tasks:"), requests[0]["text_body"].index("Waiting on you"))
        self.assertTrue(all(len(line) <= digest.WIDTH for line in requests[0]["text_body"].splitlines()))
        (self.root / "build/automations/owner-digest.json").unlink()
        self.task_lines = ["Scheduled tasks: unknown (the Task Scheduler query exited 1)."]
        code, _, requests = self.run_main([])
        self.assertEqual(code, 0)  # the digest is delivered all the same
        self.assertIn("Scheduled tasks: unknown (the Task Scheduler query exited 1).", requests[0]["text_body"])

    def test_a_healthy_set_prints_nothing(self):
        self.task_lines = []
        _, _, requests = self.run_main([])
        self.assertNotIn("Scheduled tasks", requests[0]["text_body"])

class Notices(Send):
    """The queued notices in the digest, and the batch marked only once it was delivered (D00 T03 §53)."""

    def queue(self, count, body_lines=60):
        alert = digest.load_alert(self.root)
        return [alert.record_notice("run.py", f"Office automation failed: task-{n}",
                                    "\n".join(f"log line {i} of failure {n}" for i in range(body_lines)), str(self.root))
                for n in range(count)]

    def pending(self):
        return [n["id"] for n in digest.load_alert(self.root).pending_notices(str(self.root))]

    def test_long_notices_are_summarised_in_the_body_and_whole_in_the_attachment(self):
        ids = self.queue(14)
        code, out, requests = self.run_main([])
        self.assertEqual(code, 0, out)
        body = requests[0]["text_body"]
        self.assertLessEqual(len(body.splitlines()), digest.BODY_LINES)
        self.assertIn("Notices since the last digest (14):", body)
        self.assertIn("D00 T01 §1 Ask [operator]", body)  # the waiting list is intact
        self.assertIn("Office weekly: 1 waiting on you", requests[0]["subject"])
        self.assertLess(body.index("Waiting on you"), body.index("Notices since the last digest"))
        attached = {a["filename"]: base64.b64decode(a["fileblob"]).decode() for a in requests[0]["attachments"]}
        for n in range(14):
            self.assertIn(f"task-{n}", attached["notices.txt"])
            self.assertIn(f"log line 59 of failure {n}", attached["notices.txt"])
        self.assertEqual(self.pending(), [])  # every delivered notice is marked
        self.assertTrue(ids)

    def test_a_dry_run_marks_nothing(self):
        ids = self.queue(2)
        code, out, requests = self.run_main(["--dry-run"])
        self.assertEqual((code, requests), (0, []))
        self.assertIn("Notices since the last digest (2):", out)
        self.assertEqual(self.pending(), ids)

    def test_a_refused_send_marks_nothing(self):
        ids = self.queue(2)

        def refuse(request, timeout=None):
            return self.Response(json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode())
        code, _, _ = self.run_main([], opener=refuse)
        self.assertEqual(code, 1)
        self.assertEqual(self.pending(), ids)

    def test_a_notice_recorded_during_the_send_stays_pending(self):
        self.queue(1)
        late = []

        def sending(request, timeout=None):
            late.extend(self.queue(1))  # recorded while the digest is on its way
            return self.Response(json.dumps({"data": {"succeeded": 1, "failed": 0, "email_id": "e2"}}).encode())
        code, _, _ = self.run_main([], opener=sending)
        self.assertEqual(code, 0)
        self.assertEqual(self.pending(), late)

    def test_an_unreadable_queue_is_said_in_the_digest_and_nothing_is_marked(self):
        self.queue(1)
        queue = self.root / "build" / "automations" / "notices.jsonl"
        broken = queue.read_bytes() + b"not a notice\n"
        queue.write_bytes(broken)
        code, out, requests = self.run_main([])
        self.assertEqual(code, 0, out)
        self.assertIn("Notices: the queue could not be read", requests[0]["text_body"])
        self.assertEqual(queue.read_bytes(), broken)

    def test_a_path_in_a_notice_is_cleared_in_the_body_and_the_attachment(self):
        # Review round 1, finding 2: the attachment's heading line took the subject as it came.
        alert = digest.load_alert(self.root)
        alert.record_notice("campaign", r"Cannot open C:\Users\Owner\Private\file.txt", "body", str(self.root))
        code, _, requests = self.run_main([])
        self.assertEqual(code, 0)
        attached = {a["filename"]: base64.b64decode(a["fileblob"]).decode() for a in requests[0]["attachments"]}
        for text in (requests[0]["text_body"], attached["notices.txt"]):
            self.assertNotIn("Private", text)
            self.assertNotIn(r"C:\Users", text)

    def unconfirmed_then_next(self, first_run):
        """Run `first_run`, a digest that claims its batch and never confirms it, then a normal digest; return the
        second digest's request and the queue after it."""
        ids = self.queue(1)
        first_run()
        self.assertEqual(self.pending(), [])  # claimed, so not pending until the next digest releases it
        self.age_claims(hours=2)  # past the minutes a log may lag a send
        code, _, second = self.run_main([])
        self.assertEqual(code, 0)
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        return ids, second[0], queue

    def next_week(self):
        """The next weekly run: every period already sent or being settled ends a week earlier, so the next run is a
        new week's digest and not a relaunch of the same day's (D00 T03 §53, reconciliation 11)."""
        state_path = self.root / "build/automations/owner-digest.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        for record in [state.get("delivered"), state.get("attempt"), *state.get("open", [])]:
            for key in ("start", "end"):
                if record and record.get(key):
                    record[key] = (datetime.date.fromisoformat(record[key]) - datetime.timedelta(days=7)).isoformat()
            if record and record.get("period"):
                slot = datetime.datetime.strptime(record["period"], "%Y-%m-%dT%H:%M")
                record["period"] = (slot - datetime.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")
        state_path.write_text(json.dumps(state), encoding="utf-8")

    def age_claims(self, hours):
        """Move every claim's time back by `hours`, as if the digest that made it ran that long ago."""
        import datetime
        path = self.root / "build/automations/notices.jsonl"
        notices = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for notice in notices:
            if notice.get("claimed"):
                at = datetime.datetime.strptime(notice["claimed"]["at"], "%Y-%m-%dT%H:%M:%SZ")
                notice["claimed"]["at"] = (at - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        path.write_text("".join(json.dumps(n) + "\n" for n in notices), encoding="utf-8")
        # The digest's own attempt record is the same fact (D00 T07 §3): that digest ran `hours` ago. The next run is
        # the next weekly digest, not a relaunch of the same scheduled period's (D00 T03 §53, D00 T07 §6), so the
        # periods already sent or being settled end at least one week earlier.
        state_path = self.root / "build/automations/owner-digest.json"
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            days = datetime.timedelta(days=max(7, -(-hours // 24)))
            if state.get("attempt"):
                at = datetime.datetime.strptime(state["attempt"]["at"], "%Y-%m-%dT%H:%M:%SZ")
                state["attempt"]["at"] = (at - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for record in [state.get("delivered"), state.get("attempt"), *state.get("open", [])]:
                for key in ("start", "end"):
                    if record and record.get(key):
                        record[key] = (datetime.date.fromisoformat(record[key]) - days).isoformat()
                if record and record.get("period"):
                    slot = datetime.datetime.strptime(record["period"], "%Y-%m-%dT%H:%M")
                    record["period"] = (slot - days).strftime("%Y-%m-%dT%H:%M")
            state_path.write_text(json.dumps(state), encoding="utf-8")

    def assert_sent_again_in_full(self, ids, request, queue):
        self.assertIn("Notices since the last digest (1):", request["text_body"])
        self.assertIn("(an earlier digest did not deliver it)", " ".join(request["text_body"].split()))
        attached = {a["filename"]: base64.b64decode(a["fileblob"]).decode() for a in request["attachments"]}
        self.assertIn("log line 59 of failure 0", attached["notices.txt"])
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)

    def delivered_then_mark_fails(self):
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "mark_reported", side_effect=alert.Refused("disk full")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code, _, sent = self.run_main([])
        self.assertEqual(code, 1)
        return sent[0]["subject"]

    def test_a_delivered_batch_that_cannot_be_marked_is_confirmed_by_the_log_and_never_sent_again(self):
        # Completion review: the send succeeds and the mark fails (a full disk); SMTP2GO's log shows the digest.
        subject = []
        first = lambda: subject.append(self.delivered_then_mark_fails())
        ids = self.queue(1)
        first()
        for evidence in (self.root / "scratch" / "office-digest-evidence").glob("*.json"):
            evidence.unlink()  # the second store failed too: only SMTP2GO's log can say
        self.age_claims(hours=2)
        self.activity = [{"event": "delivered", "email_id": "e1", "subject": subject[0]}]
        code, out, second = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("Notices since the last digest", second[0]["text_body"])
        self.assertIn("1 confirmed sent", out)
        search = self.searches[-1]
        self.assertEqual(search["search_subject"], subject[0])
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)

    def test_a_batch_the_log_does_not_show_and_nothing_proves_sent_is_sent_again(self):
        self.activity = []
        self.assert_sent_again_in_full(*self.unconfirmed_then_next(self.interrupted_send))

    def test_a_digest_the_log_does_not_show_yet_but_smtp2go_accepted_is_not_repeated(self):
        self.queue(1)
        self.delivered_then_mark_fails()
        self.age_claims(hours=2)
        self.activity = []  # the log lags or has purged it; the digest's own record says it was accepted
        code, _, second = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("Notices since the last digest", second[0]["text_body"])

    def interrupted_send(self):
        def interrupted(request, timeout=None):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_main([], opener=interrupted)

    def test_a_digest_smtp2go_accepted_whose_record_is_gone_is_repeated_once_labelled(self):
        # The owner's choice of 2026-11-13 (D00 T03 §56) for the one state nothing can decide: SMTP2GO accepted the
        # digest, the mark failed, and the PC was off past SMTP2GO's history. Acceptance is not delivery (a bounce
        # follows it as easily), so the next digest carries those notices again in full, labelled.
        ids = self.queue(1)
        self.delivered_then_mark_fails()
        self.assertEqual(len(list((self.root / "scratch" / "office-digest-evidence").glob("*.json"))), 1)
        self.age_claims(hours=24 * 6)
        self.activity = OSError("SMTP2GO no longer holds it")
        code, out, second = self.run_main([])
        self.assertEqual(code, 0)
        body = " ".join(second[0]["text_body"].split())
        self.assertNotIn("Notices since the last digest", body)  # not presented as new
        self.assertIn("1 notice(s) of the digest of", body)
        self.assertIn("could not be confirmed delivered", body)
        self.assertIn("may already have reached you", body)
        self.assertNotIn("1 confirmed sent", out)  # the record of acceptance is not taken as delivery
        self.assertIn("0 confirmed sent, 0 not sent, 0 kept to ask again, 1 past the log (sent again in full, labelled)",
                      out)  # what the run prints says what the email does
        self.assertNotIn("not sent again", out)
        attached = {a["filename"]: base64.b64decode(a["fileblob"]).decode() for a in second[0]["attachments"]}
        self.assertIn("it may already have reached you", attached["notices.txt"])  # the one labelled repeat
        self.assertIn("log line 59 of failure 0", attached["notices.txt"])  # in full: nothing is lost
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)  # delivered and recorded by this digest
        self.next_week()
        code, _, third = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("could not be confirmed", third[0]["text_body"])  # once, and never again
        self.assertNotIn("Notices since the last digest", third[0]["text_body"])
        self.assertNotIn("attachments", third[0])

    def test_a_log_that_cannot_be_read_keeps_the_claim_until_it_can_judge_it_or_the_evidence_is_gone(self):
        ids = self.queue(1)
        self.interrupted_send()  # cut off mid-send: no proof of delivery either way
        self.age_claims(hours=2)
        self.activity = OSError("SMTP2GO is down")
        code, out, second = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("Notices since the last digest", second[0]["text_body"])  # neither repeated nor lost
        self.assertIn("1 kept to ask again", out)
        self.assertEqual(self.pending(), [])
        self.age_claims(hours=24 * 6)  # past the five days SMTP2GO keeps its activity log
        code, _, third = self.run_main([])
        self.assertEqual(code, 0)
        body = " ".join(third[0]["text_body"].split())
        self.assertNotIn("Notices since the last digest", body)  # not presented as new
        self.assertIn("1 notice(s) of the digest of", body)
        self.assertIn("could not be confirmed delivered", body)
        self.assertIn("may already have reached you", body)
        attached = {a["filename"]: base64.b64decode(a["fileblob"]).decode() for a in third[0]["attachments"]}
        self.assertIn("it may already have reached you", attached["notices.txt"])  # the one labelled repeat
        self.assertIn("log line 59 of failure 0", attached["notices.txt"])  # its full text: nothing is lost
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)  # closed only after that delivery
        self.next_week()
        code, _, fourth = self.run_main([])
        self.assertNotIn("could not be confirmed", fourth[0]["text_body"])  # and never again

    def test_a_mark_refused_twice_then_written_closes_the_batch(self):
        ids = self.queue(1)
        alert = digest.load_alert(self.root)
        real, calls = alert.mark_reported, []

        def flaky(batch, root):
            calls.append(1)
            if len(calls) < 3:
                raise alert.Refused("the file is held for a moment")
            return real(batch, root)
        with mock.patch.object(alert, "mark_reported", flaky), mock.patch.object(digest, "load_alert", return_value=alert):
            code, _, _ = self.run_main([])
        self.assertEqual((code, len(calls)), (0, 3))
        self.assertEqual(self.pending(), [])
        self.assertEqual(alert.claimed_notices(str(self.root)), [])
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)

    def test_a_relaunch_of_the_weekly_run_after_a_delivered_digest_sends_nothing(self):
        # Reconciliation 11: the send succeeds, the mark fails, the run exits 1, and Task Scheduler restarts the task
        # (three more launches ten minutes apart, D00 T07 §4). One email a week: the relaunches send nothing.
        self.queue(1)
        self.delivered_then_mark_fails()
        sends = []
        for _ in range(3):
            code, out, sent = self.run_main([])
            self.assertEqual(code, 0, out)
            self.assertIn("already went out or is being settled", out)
            sends += sent
        self.assertEqual(sends, [])

    def test_a_relaunch_still_sends_a_digest_whose_send_surely_failed(self):
        self.queue(1)

        def refuse(request, timeout=None):
            raise digest.load_alert(self.root).Refused("SMTP2GO refused the message")
        code, _, _ = self.run_main([], opener=refuse)
        self.assertEqual(code, 1)
        code, out, sent = self.run_main([])
        self.assertEqual(code, 0, out)
        self.assertEqual(len(sent), 1)  # a failed attempt is owed: the relaunch sends it

    def test_a_weekly_run_on_another_day_is_due_as_before(self):
        self.queue(1)
        self.assertEqual(self.run_main([])[0], 0)
        state_path = self.root / "build/automations/owner-digest.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["delivered"]["end"] = "2000-01-03"  # last week's digest
        state["delivered"]["period"] = "2000-01-03T07:00"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        code, _, sent = self.run_main([])
        self.assertEqual((code, len(sent)), (0, 1))

    def _local_dt(self, year, month, day, hour, minute):
        """Return `(local_date, utc_datetime)` for a local wall-clock instant on that fixture date."""
        local_dt = datetime.datetime(year, month, day, hour, minute).astimezone()
        return local_dt.date(), local_dt.astimezone(datetime.timezone.utc)

    def _run_weekly_at(self, year, month, day, hour, minute, opener=None, sent=None):
        """Run `owner-digest.py` without `--retry` (as Task Scheduler does) at a specific local instant."""
        today, now = self._local_dt(year, month, day, hour, minute)
        return self.run_main([], opener=opener, today=today, now=now, sent=sent)

    def test_midnight_crossing_relaunch_suppresses_second_send_and_preserves_receipt(self):
        # D00 T07 §6: Monday 23:55 delivery fails marking notices (exit 1); Tuesday 00:05 Task Scheduler relaunch
        # without --retry must send nothing and keep receipt token/dates intact; next Monday 07:00 sends once and
        # includes progress dated on the original Monday delivery date.
        self.queue(1)
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "mark_reported", side_effect=alert.Refused("disk full")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code1, out1, sent1 = self._run_weekly_at(2026, 11, 30, 23, 55)
        self.assertEqual((code1, len(sent1)), (1, 1), out1)

        state_path = self.root / "build/automations/owner-digest.json"
        first_delivered = json.loads(state_path.read_text(encoding="utf-8"))["delivered"]
        self.assertEqual(first_delivered["end"], "2026-11-30")

        # Tuesday 00:05 relaunch (no --retry): same scheduled period -> exit 0, 0 sends, receipt unchanged.
        code2, out2, sent2 = self._run_weekly_at(2026, 12, 1, 0, 5)
        self.assertEqual((code2, len(sent2)), (0, 0), out2)
        self.assertIn("already went out or is being settled", out2)
        after_relaunch = json.loads(state_path.read_text(encoding="utf-8"))["delivered"]
        self.assertEqual(after_relaunch["token"], first_delivered["token"])
        self.assertEqual(after_relaunch["start"], first_delivered["start"])
        self.assertEqual(after_relaunch["end"], first_delivered["end"])

        # Add a verified receipt dated on the original delivery date (2026-11-30) and run next Monday 07:00.
        receipt_dir = self.root / "docs" / "reviews"
        receipt_dir.mkdir(parents=True, exist_ok=True)
        (receipt_dir / "d00-t01-s2.json").write_text(json.dumps({
            "ref": "D00 T01 §2", "title": "Late Monday Verification", "date": "2026-11-30",
        }), encoding="utf-8")
        real_verified = digest.verified_since
        row = mock.Mock(done=True, receipt="docs/reviews/d00-t01-s2.json", ref="D00 T01 §2",
                        title="Late Monday Verification")
        with mock.patch.object(digest, "verified_since",
                               side_effect=lambda r, _rows, td, since=None: real_verified(r, {"x": row}, td, since)):
            code3, out3, sent3 = self._run_weekly_at(2026, 12, 7, 7, 0)
        self.assertEqual((code3, len(sent3)), (0, 1), out3)
        self.assertIn("Late Monday Verification", sent3[0]["text_body"])

    def test_sunday_late_run_relaunch_after_monday_midnight_suppressed_then_monday_0700_sends(self):
        # D00 T07 §6 plan review gap 2: delayed Sunday 23:55 delivery (StartWhenAvailable) + Monday 00:05 restart
        # share the prior Monday 07:00 period; Monday 07:00 starts the new weekly period and delivers normally.
        self.queue(1)
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "mark_reported", side_effect=alert.Refused("disk full")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code1, out1, sent1 = self._run_weekly_at(2026, 12, 6, 23, 55)
        self.assertEqual((code1, len(sent1)), (1, 1), out1)

        code2, out2, sent2 = self._run_weekly_at(2026, 12, 7, 0, 5)
        self.assertEqual((code2, len(sent2)), (0, 0), out2)
        self.assertIn("already went out or is being settled", out2)

        code3, out3, sent3 = self._run_weekly_at(2026, 12, 7, 7, 0)
        self.assertEqual((code3, len(sent3)), (0, 1), out3)
        state = json.loads((self.root / "build/automations/owner-digest.json").read_text(encoding="utf-8"))
        self.assertEqual(state["delivered"]["start"], "2026-12-06")
        self.assertEqual(state["delivered"]["end"], "2026-12-07")

    def test_unresolved_same_period_attempt_suppressed_across_midnight_while_definite_failure_retries(self):
        # D00 T07 §6 plan review gap 3: an unresolved `unsure` attempt is settled first and still suppresses a
        # midnight-crossing relaunch, while a definite `failed` attempt remains owed and sends on relaunch.
        def timeout_opener(request, timeout=None):
            raise TimeoutError("timed out")

        code1, out1, _ = self._run_weekly_at(2026, 11, 30, 23, 55, opener=timeout_opener)
        self.assertEqual(code1, 1, out1)
        settle_calls = []

        def pending_log(subject, since):
            settle_calls.append(subject)
            return ("pending", "")

        code2, out2, sent2 = self._run_weekly_at(2026, 12, 1, 0, 5, sent=pending_log)
        self.assertEqual((code2, len(sent2)), (0, 0), out2)
        self.assertTrue(settle_calls, "settlement must still run before the period guard")
        self.assertIn("already went out or is being settled", out2)

        # Definite failure in a fresh state still retries across midnight.
        (self.root / "build/automations/owner-digest.json").unlink()

        def refuse_opener(request, timeout=None):
            return self.Response(json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode())

        code3, out3, _ = self._run_weekly_at(2026, 11, 30, 23, 55, opener=refuse_opener)
        self.assertEqual(code3, 1, out3)
        code4, out4, sent4 = self._run_weekly_at(2026, 12, 1, 0, 5)
        self.assertEqual((code4, len(sent4)), (0, 1), out4)

    def test_malformed_delivery_timestamp_rejected_by_load_without_echoing_value(self):
        # Round 1 finding 1 (D00 T07 §6): malformed `delivered.at` returns StateError without leaking its value.
        state = digest.digest_state.fresh()
        state["delivered"] = {"start": "2026-11-23", "end": "2026-11-30", "token": "abcd1234",
                              "email_id": "e1", "at": "secret-malformed-value", "confirmed": True}
        state_path = self.root / "build/automations/owner-digest.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state), encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            code, out, sent = self._run_weekly_at(2026, 12, 1, 0, 5)
        self.assertEqual((code, len(sent)), (2, 0), out + err.getvalue())
        self.assertIn("invalid delivery timestamp", err.getvalue())
        self.assertNotIn("secret-malformed-value", out + err.getvalue())

    def test_persisted_period_survives_host_timezone_change_across_midnight(self):
        # Round 1 finding 2 (D00 T07 §6): delivered Monday 07:01 UTC+02 (`05:01Z`) persists `period` 2026-11-30T07:00;
        # a Tuesday 00:05 UTC relaunch stays suppressed even though 05:01Z would look like Monday 05:01 under UTC.
        state = digest.digest_state.fresh()
        state["delivered"] = {"start": "2026-11-23", "end": "2026-11-30", "token": "abcd1234",
                              "email_id": "e1", "at": "2026-11-30T05:01:00Z",
                              "period": "2026-11-30T07:00", "confirmed": True}
        tue_utc = datetime.datetime(2026, 12, 1, 0, 5, tzinfo=datetime.timezone.utc)
        self.assertTrue(digest.digest_state.sent_in_period(state, datetime.date(2026, 12, 1), tue_utc))

    def test_schedule_is_read_from_tasks_manifest(self):
        # Round 1 finding 3 (D00 T07 §6): changing the weekly trigger in `.conclave/automations/tasks.json` to 08:00
        # makes a delayed Monday 07:30 delivery belong to the prior period, so the genuine 08:00 run sends normally.
        tasks_path = self.root / ".conclave/automations/tasks.json"
        tasks_path.parent.mkdir(parents=True, exist_ok=True)
        tasks_path.write_text(json.dumps({
            "schema_version": 1,
            "tasks": [{"name": "office-owner-digest", "trigger": {"weekly": "Monday", "at": "08:00"}}],
        }), encoding="utf-8")
        code1, out1, sent1 = self._run_weekly_at(2026, 12, 7, 7, 30)
        self.assertEqual((code1, len(sent1)), (0, 1), out1)
        code2, out2, sent2 = self._run_weekly_at(2026, 12, 7, 8, 0)
        self.assertEqual((code2, len(sent2)), (0, 1), out2)

    def test_persisted_sending_attempt_suppressed_across_midnight_preserving_state(self):
        # D00 T07 §8: sole same-period `sending` attempt runs settlement first, suppresses midnight-crossing
        # relaunch (exit 0, 0 sends), and preserves the persisted `sending` attempt and `delivered` receipt.
        _, mon_late_utc = self._local_dt(2026, 11, 30, 23, 55)
        state = digest.digest_state.fresh()
        state["delivered"] = {"start": "2026-11-16", "end": "2026-11-23", "token": "prev1111",
                              "email_id": "e0", "at": "2026-11-23T05:00:30Z",
                              "period": "2026-11-23T07:00", "confirmed": True}
        state["attempt"] = {"token": "send2222", "subject": "Rizonesoft Office weekly digest (send2222)",
                            "start": "2026-11-23", "end": "2026-11-30",
                            "at": mon_late_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "period": "2026-11-30T07:00", "stage": "sending"}
        state_path = self.root / "build/automations/owner-digest.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state), encoding="utf-8")

        settle_calls = []

        def pending_log(subject, since):
            settle_calls.append(subject)
            return ("pending", "")

        code, out, sent = self._run_weekly_at(2026, 12, 1, 0, 5, sent=pending_log)
        self.assertEqual((code, len(sent)), (0, 0), out)
        self.assertEqual(settle_calls, ["Rizonesoft Office weekly digest (send2222)"])
        self.assertIn("already went out or is being settled", out)
        reloaded = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(reloaded["attempt"]["token"], "send2222")
        self.assertEqual(reloaded["attempt"]["period"], "2026-11-30T07:00")
        self.assertEqual((reloaded["attempt"]["start"], reloaded["attempt"]["end"]), ("2026-11-23", "2026-11-30"))
        self.assertEqual(reloaded["attempt"]["stage"], "sending")
        self.assertEqual(reloaded["delivered"], state["delivered"])

    def test_persisted_open_entry_suppressed_across_midnight_preserving_state(self):
        # D00 T07 §8: sole same-period unresolved `open` entry runs settlement first, suppresses midnight-crossing
        # relaunch (exit 0, 0 sends), and preserves the persisted `open` entry and `delivered` receipt.
        _, mon_late_utc = self._local_dt(2026, 11, 30, 23, 55)
        state = digest.digest_state.fresh()
        state["delivered"] = {"start": "2026-11-16", "end": "2026-11-23", "token": "prev1111",
                              "email_id": "e0", "at": "2026-11-23T05:00:30Z",
                              "period": "2026-11-23T07:00", "confirmed": True}
        state["open"] = [{"token": "open3333", "subject": "Rizonesoft Office weekly digest (open3333)",
                          "start": "2026-11-23", "end": "2026-11-30",
                          "at": mon_late_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "period": "2026-11-30T07:00", "stage": "unsure"}]
        state_path = self.root / "build/automations/owner-digest.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state), encoding="utf-8")

        settle_calls = []

        def pending_log(subject, since):
            settle_calls.append(subject)
            return ("pending", "")

        code, out, sent = self._run_weekly_at(2026, 12, 1, 0, 5, sent=pending_log)
        self.assertEqual((code, len(sent)), (0, 0), out)
        self.assertEqual(settle_calls, ["Rizonesoft Office weekly digest (open3333)"])
        self.assertIn("already went out or is being settled", out)
        reloaded = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(len(reloaded["open"]), 1)
        self.assertEqual(reloaded["open"][0]["token"], "open3333")
        self.assertEqual(reloaded["open"][0]["period"], "2026-11-30T07:00")
        self.assertEqual((reloaded["open"][0]["start"], reloaded["open"][0]["end"]), ("2026-11-23", "2026-11-30"))
        self.assertEqual(reloaded["delivered"], state["delivered"])

    def test_the_labelled_repeat_is_sent_even_when_the_old_record_cannot_be_removed(self):
        # Round 1 (D00 T03 §56): a scanner holding the old record of acceptance open must not cost the digest.
        ids = self.queue(1)
        self.delivered_then_mark_fails()
        self.age_claims(hours=24 * 6)
        self.activity = OSError("SMTP2GO no longer holds it")
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert.os, "unlink", side_effect=PermissionError(13, "in use by another process")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code, out, second = self.run_main([])
        self.assertEqual(code, 0, out)
        self.assertIn("may already have reached you", " ".join(second[0]["text_body"].split()))
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)

    def test_an_unconfirmed_notice_is_carried_until_a_digest_that_delivers_it_is_recorded(self):
        # Reconciliation review 7: the digest that carries an unconfirmed notice claims it like any other. Under the
        # owner's choice (D00 T03 §56) a second digest whose record is lost the same way carries it once more.
        ids = self.queue(1)
        self.interrupted_send()
        self.age_claims(hours=24 * 6)
        self.activity = OSError("SMTP2GO no longer holds it")
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "mark_reported", side_effect=alert.Refused("disk full")), \
                mock.patch.object(digest, "load_alert", return_value=alert):
            code, _, carried = self.run_main([])  # it goes out in full, labelled, and the mark fails
        self.assertEqual(code, 1)
        self.assertIn("could not be confirmed delivered", " ".join(carried[0]["text_body"].split()))
        self.age_claims(hours=24 * 6)
        code, out, again = self.run_main([])  # that digest's record is gone too: carried again, and now recorded
        self.assertEqual(code, 0)
        self.assertIn("could not be confirmed delivered", " ".join(again[0]["text_body"].split()))
        self.assertNotIn("Notices since the last digest", again[0]["text_body"])
        self.assertNotIn("1 confirmed sent", out)
        queue = [json.loads(line) for line in (self.root / "build/automations/notices.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([n["id"] for n in queue if n["reported"]], ids)
        self.next_week()
        code, _, after = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("could not be confirmed", after[0]["text_body"])  # delivered and recorded: never again
        self.assertNotIn("Notices since the last digest", after[0]["text_body"])

    def test_another_digest_with_the_same_counts_is_never_taken_as_the_evidence(self):
        # Reconciliation review 4: subjects repeat week to week, so each digest's subject carries its own id.
        ids = self.queue(1)

        def interrupted(request, timeout=None):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_main([], opener=interrupted)
        self.next_week()
        code, _, second = self.run_main([])  # at once: the young claim is kept, a new digest goes out
        self.assertEqual(code, 0)
        self.age_claims(hours=2)
        self.activity = [{"event": "delivered", "email_id": "e1", "subject": second[0]["subject"]}]
        code, _, third = self.run_main([])
        self.assertEqual(code, 0)
        self.assert_sent_again_in_full(ids, third[0], [json.loads(line) for line in (
            self.root / "build/automations/notices.jsonl").read_text(encoding="utf-8").splitlines()])
        self.assertNotEqual(second[0]["subject"], third[0]["subject"])

    def test_a_digest_the_log_shows_bounced_is_sent_again(self):
        subject = []
        ids = self.queue(1)
        subject.append(self.delivered_then_mark_fails())
        self.age_claims(hours=2)
        self.activity = [{"event": "processed", "email_id": "e1", "subject": subject[0]},
                         {"event": "hard-bounced", "email_id": "e1", "subject": subject[0]}]
        code, _, second = self.run_main([])
        self.assertEqual(code, 0)
        self.assert_sent_again_in_full(ids, second[0], [json.loads(line) for line in (
            self.root / "build/automations/notices.jsonl").read_text(encoding="utf-8").splitlines()])

    def test_a_send_interrupted_after_the_claim_loses_nothing(self):
        # Reconciliation review: the process stops between the claim and the send's end.
        def first():
            def interrupted(request, timeout=None):
                raise KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                self.run_main([], opener=interrupted)
        self.assert_sent_again_in_full(*self.unconfirmed_then_next(first))

    def test_a_refused_send_whose_release_fails_loses_nothing(self):
        def first():
            alert = digest.load_alert(self.root)

            def refuse(request, timeout=None):
                return self.Response(json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode())
            with mock.patch.object(alert, "release_claim", side_effect=alert.Refused("read-only")), \
                    mock.patch.object(digest, "load_alert", return_value=alert):
                self.assertEqual(self.run_main([], opener=refuse)[0], 1)
        self.assert_sent_again_in_full(*self.unconfirmed_then_next(first))

    def test_a_notice_sent_once_carries_no_repeat_mark(self):
        self.queue(1)
        code, _, requests = self.run_main([])
        self.assertEqual(code, 0)
        self.assertNotIn("may repeat", requests[0]["text_body"])
    def test_a_batch_that_cannot_be_claimed_is_not_sent(self):
        self.queue(1)
        alert = digest.load_alert(self.root)
        with mock.patch.object(alert, "claim_notices", side_effect=alert.Refused("read-only")):
            with mock.patch.object(digest, "load_alert", return_value=alert):
                code, _, requests = self.run_main([])
        self.assertEqual((code, requests), (1, []))
        self.assertEqual(len(self.pending()), 1)

    def test_list_shows_every_unfinished_notice_with_its_text(self):
        alert = digest.load_alert(self.root)
        first, second, third = self.queue(3)
        alert.claim_notices([first], "d1", str(self.root), "s1")
        alert.claim_notices([third], "d3", str(self.root), "s3")
        alert.mark_unconfirmed("d3", str(self.root))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(alert.main(["--list"], root=str(self.root)), 0)
        heads = [line for line in out.getvalue().splitlines() if not line.startswith("    ")]
        self.assertEqual([line.split()[0] for line in heads], ["pending", "claimed", "unconfirmed"])
        self.assertIn("task-1", heads[0])
        self.assertIn("task-0", heads[1])
        self.assertIn("task-2", heads[2])
        self.assertIn("    log line 59 of failure 2", out.getvalue())  # the text of each, unconfirmed included

    def test_no_notices_adds_no_part(self):
        code, _, requests = self.run_main([])
        self.assertNotIn("Notices", requests[0]["text_body"])
        self.assertNotIn("attachments", requests[0])


class Repository(unittest.TestCase):
    def test_the_digest_of_this_repository_prints(self):
        r = subprocess.run([sys.executable, str(REPO / "scripts/owner-digest.py"), "--dry-run"], capture_output=True,
                           text=True, encoding="utf-8", timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Subject: Office weekly:", r.stdout)


if __name__ == "__main__":
    unittest.main()
