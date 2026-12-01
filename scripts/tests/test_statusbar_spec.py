# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Status Bar Chapter, customize persistence, Zoom dialog and SPEC validator (D02 T02 §6)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "scripts" / "lib") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import statusbar_spec as sb
import shell_layout as sl


class StatusBarSpecValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec_text = sb.SPEC_PATH.read_text(encoding="utf-8")
        cls.statusbar_records = json.loads(sb.STATUSBAR_PATH.read_text(encoding="utf-8"))
        cls.chrome_records = json.loads(sb.CHROME_PATH.read_text(encoding="utf-8"))
        cls.tokens_data = json.loads(sb.TOKENS_PATH.read_text(encoding="utf-8"))

    def test_committed_spec_passes_and_cli_exits_zero(self) -> None:
        self.assertEqual(
            sb.validate_statusbar_spec(self.spec_text, self.statusbar_records, self.chrome_records, self.tokens_data),
            [],
        )
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check-statusbar-spec.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    def test_cli_fails_on_empty_status_bar_chapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "SPEC.md"
            bad.write_text("# Spec\n\n## Status bar\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "check-statusbar-spec.py"), "--spec", str(bad)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("missing exact citation", proc.stdout)

    def test_removed_menu_item_fails(self) -> None:
        altered = self.spec_text.replace("word.statusbar.customize.signatures", "word.statusbar.customize.removed")
        probs = sb.validate_statusbar_spec(altered, self.statusbar_records, self.chrome_records, self.tokens_data)
        self.assertTrue(any("word.statusbar.customize.signatures" in p for p in probs), probs)

    def test_inverted_menu_checked_state_fails(self) -> None:
        # Signatures is captured `checked`; flipping it to `unchecked` in SPEC.md MUST fail.
        lines = self.spec_text.splitlines()
        mutated = [
            line.replace("| `checked` |", "| `unchecked` |") if "word.statusbar.customize.signatures" in line else line
            for line in lines
        ]
        probs = sb.validate_statusbar_spec("\n".join(mutated), self.statusbar_records, self.chrome_records, self.tokens_data)
        self.assertTrue(any("word.statusbar.customize.signatures" in p and "checked" in p for p in probs), probs)

    def test_zoom_percent_button_described_as_slider_fails(self) -> None:
        lines = self.spec_text.splitlines()
        mutated = [
            line.replace("| `button` |", "| `slider` |") if "word.statusbar.right.zoom-2" in line else line
            for line in lines
        ]
        probs = sb.validate_statusbar_spec("\n".join(mutated), self.statusbar_records, self.chrome_records, self.tokens_data)
        self.assertTrue(any("word.statusbar.right.zoom-2" in p for p in probs), probs)


class StatusBarLayoutAndBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.statusbar_records = json.loads(sb.STATUSBAR_PATH.read_text(encoding="utf-8"))
        cls.tokens_data = json.loads(sb.TOKENS_PATH.read_text(encoding="utf-8"))
        cls.initial_checks = {
            r["label"]: bool(r["checked"])
            for r in cls.statusbar_records
            if r.get("kind") == "menuItem"
        }

    def test_layout_reference_and_narrow_widths_never_overlap(self) -> None:
        fhd = sb.compute_statusbar_layout(1920, self.statusbar_records, tokens_data=self.tokens_data)
        self.assertEqual(fhd["bar"].height, 22)
        self.assertEqual(fhd["displaced"], [])
        self.assertIn("word.statusbar.right.zoom-2", fhd["items"])

        for narrow_w in (800, 600):
            narrow = sb.compute_statusbar_layout(narrow_w, self.statusbar_records, tokens_data=self.tokens_data)
            self.assertTrue(narrow["displaced"], f"expected displacement at {narrow_w}px")
            self.assertIn("word.statusbar.right.zoom-2", narrow["items"])
            ordered = sorted(narrow["items"].items(), key=lambda kv: kv[1].x)
            for (_, a), (_, b) in zip(ordered, ordered[1:]):
                self.assertLessEqual(a.x + a.width, b.x)

    def test_customize_toggle_menu_reopen_toggle_back_and_restart_persistence(self) -> None:
        prefs = sb.StatusBarPreferences(self.initial_checks)
        # Signatures is checked=True in capture but absent from bar until document state activates it.
        self.assertTrue(prefs.checks["Signatures"])
        self.assertNotIn("state:Signatures", prefs.visible_bar_ids())
        prefs.set_document_state("Signatures", True)
        self.assertIn("state:Signatures", prefs.visible_bar_ids())

        # Open menu via keyboard, toggle View Shortcuts off (hides all 3 view buttons), close, persist and restart.
        prefs.open_menu(from_focus="word.statusbar.left.word-count")
        self.assertEqual(prefs.active_focus, "word.statusbar.customize")
        self.assertFalse(prefs.toggle("View Shortcuts"))
        for vid in ("word.statusbar.right.read-mode", "word.statusbar.right.print-layout", "word.statusbar.right.web-layout"):
            self.assertNotIn(vid, prefs.visible_bar_ids())
        prefs.close_menu()
        self.assertEqual(prefs.active_focus, "word.statusbar.left.word-count")

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "statusbar-word.json"
            prefs.save_atomic(store)
            restarted = sb.StatusBarPreferences.load(store)
            self.assertFalse(restarted.checks["View Shortcuts"])
            # Reopen menu and toggle back restores all 3 view buttons.
            restarted.open_menu()
            self.assertTrue(restarted.toggle("View Shortcuts"))
            for vid in ("word.statusbar.right.read-mode", "word.statusbar.right.print-layout", "word.statusbar.right.web-layout"):
                self.assertIn(vid, restarted.visible_bar_ids())
            restarted.close_menu()

        # Shortcut scope preservation: Alt+Q remains search, Ctrl+K remains Insert Hyperlink.
        self.assertEqual(sl.resolve_shortcut("Alt+Q")["owner"], "shell.titlebar.search")
        self.assertEqual(sl.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"], "word.command.hyperlink")

    def test_zoom_boundaries_invalid_entry_cancel_and_both_entry_points(self) -> None:
        z = sb.ZoomController()
        self.assertEqual(z.percent, 100)
        self.assertEqual(z.step_in(), 110)
        self.assertEqual(z.step_out(), 100)
        self.assertEqual(z.set_slider(101), 100)  # Center detent snaps to 100%.
        self.assertEqual(z.set_slider(5), 10)     # Clamps at 10% floor.
        self.assertEqual(z.set_slider(650), 500)  # Clamps at 500% ceiling.

        # Entry point 1: status bar percentage button -> invalid entry refused, cancel keeps active zoom.
        z.open_dialog(entry_point="word.statusbar.right.zoom-2")
        self.assertFalse(z.apply_dialog_entry("9"))
        self.assertTrue(z.dialog_open)
        self.assertIn("10%", z.dialog_error)
        self.assertFalse(z.apply_dialog_entry("abc"))
        self.assertTrue(z.dialog_open)
        z.cancel_dialog()
        self.assertFalse(z.dialog_open)
        self.assertEqual(z.percent, 500)

        # Successful apply from status bar percentage button.
        z.open_dialog(entry_point="word.statusbar.right.zoom-2")
        self.assertTrue(z.apply_dialog_entry("125%"))
        self.assertFalse(z.dialog_open)
        self.assertEqual(z.percent, 125)

        # Entry point 2: ribbon View > Zoom (word.view.zoom.zoom) applies cleanly.
        z.open_dialog(entry_point="word.view.zoom.zoom")
        self.assertTrue(z.apply_dialog_entry("200"))
        self.assertEqual(z.percent, 200)

        # View selection and reversal.
        self.assertEqual(z.set_view("read-mode"), "read-mode")
        self.assertEqual(z.set_view("web-layout"), "web-layout")
        self.assertEqual(z.set_view("print-layout"), "print-layout")


if __name__ == "__main__":
    unittest.main()
