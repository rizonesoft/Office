# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Shell Layout Chapter, SVG diagram and behavioural contracts (D02 T02 §3)."""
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

import shell_layout as sl


class ShellSpecValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec_text = sl.SPEC_PATH.read_text(encoding="utf-8")
        cls.svg_text = sl.SVG_PATH.read_text(encoding="utf-8")
        cls.chrome_records = json.loads(sl.CHROME_PATH.read_text(encoding="utf-8"))
        cls.tokens_data = json.loads(sl.TOKENS_PATH.read_text(encoding="utf-8"))
        cls.panes_records = json.loads(sl.PANES_PATH.read_text(encoding="utf-8"))

    def test_committed_spec_and_svg_pass(self) -> None:
        problems = sl.validate_shell_spec(
            self.spec_text,
            self.svg_text,
            self.chrome_records,
            self.tokens_data,
            self.panes_records,
        )
        self.assertEqual(problems, [])

    def test_cli_check_shell_spec_exits_zero_and_fails_on_altered_spec(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check-shell-spec.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

        with tempfile.TemporaryDirectory() as tmp:
            bad_spec = Path(tmp) / "SPEC.md"
            bad_spec.write_text("# Spec\n\n## Tokens\n", encoding="utf-8")
            bad_proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "check-shell-spec.py"), "--spec", str(bad_spec)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad_proc.returncode, 1, bad_proc.stdout + bad_proc.stderr)
            self.assertIn("missing '## Shell'", bad_proc.stdout)

    def test_missing_shell_id_fails(self) -> None:
        altered = self.spec_text.replace("shell.titlebar.search", "shell.titlebar.removed")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("shell.titlebar.search" in p for p in problems), problems)

    def test_missing_outlook_variant_fails(self) -> None:
        altered = self.spec_text.replace("Outlook Compose", "Mail Window")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("Outlook Compose" in p for p in problems), problems)

    def test_missing_svg_region_fails(self) -> None:
        altered_svg = self.svg_text.replace('id="region-messageBar"', 'id="region-other"')
        problems = sl.validate_shell_spec(
            self.spec_text, altered_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("region-messageBar" in p for p in problems), problems)

    def test_wrong_svg_height_label_fails(self) -> None:
        altered_svg = self.svg_text.replace('data-height-px="32"', 'data-height-px="40"')
        problems = sl.validate_shell_spec(
            self.spec_text, altered_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("height mismatch" in p for p in problems), problems)

    def test_missing_word_pane_citation_fails(self) -> None:
        altered = self.spec_text.replace("word.panes.format-shape", "word.panes.removed")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("word.panes.format-shape" in p for p in problems), problems)


class ShellLayoutGeometryTests(unittest.TestCase):
    def test_fhd_unobstructed_and_message_bar_toggle(self) -> None:
        base = sl.compute_shell_layout(1920, 1032)
        self.assertEqual(base["searchMode"], "full-box")
        self.assertEqual(base["regions"]["documentArea"], sl.Rect(0, 178, 1920, 832))
        self.assertEqual(base["regions"]["statusbar"], sl.Rect(0, 1010, 1920, 22))

        with_bar = sl.compute_shell_layout(1920, 1032, message_bar_visible=True)
        self.assertEqual(with_bar["regions"]["messageBar"], sl.Rect(0, 178, 1920, 32))
        self.assertEqual(with_bar["regions"]["documentArea"], sl.Rect(0, 210, 1920, 800))

        restored = sl.compute_shell_layout(1920, 1032, message_bar_visible=False)
        self.assertEqual(restored["regions"]["documentArea"], base["regions"]["documentArea"])

    def test_narrow_window_compact_search_and_two_pane_competition(self) -> None:
        # 1024px with two 350px panes: 1024 - 360 = 664px available -> both clamp proportionally >= 211px.
        mid = sl.compute_shell_layout(1024, 768, left_pane_width=350, right_pane_width=350)
        self.assertEqual(mid["searchMode"], "full-box")
        self.assertGreaterEqual(mid["regions"]["documentArea"].width, sl.MIN_DOCUMENT_WIDTH)
        self.assertGreaterEqual(mid["regions"]["leftPane"].width, sl.MIN_PANE_WIDTH)
        self.assertGreaterEqual(mid["regions"]["rightPane"].width, sl.MIN_PANE_WIDTH)
        self.assertEqual(mid["stackedPanes"], [])

        # 800px with two 320px panes: 800 - 360 = 440px >= 422px -> clamps both; at 760px: 400px < 422px -> right stacks.
        narrow = sl.compute_shell_layout(800, 600, left_pane_width=320, right_pane_width=320)
        self.assertEqual(narrow["searchMode"], "compact-icon")
        self.assertGreaterEqual(narrow["regions"]["documentArea"].width, sl.MIN_DOCUMENT_WIDTH)

        tight = sl.compute_shell_layout(760, 600, left_pane_width=320, right_pane_width=320)
        self.assertEqual(tight["stackedPanes"], ["right"])
        self.assertNotIn("rightPane", tight["regions"])
        self.assertGreaterEqual(tight["regions"]["documentArea"].width, sl.MIN_DOCUMENT_WIDTH)

    def test_min_pane_width_floor_enforced(self) -> None:
        out = sl.compute_shell_layout(1920, 1032, right_pane_width=120)
        self.assertEqual(out["regions"]["rightPane"].width, sl.MIN_PANE_WIDTH)
        self.assertEqual(out["regions"]["documentArea"].width, 1920 - sl.MIN_PANE_WIDTH)

    def test_qat_below_and_display_modes(self) -> None:
        below = sl.compute_shell_layout(1920, 1032, qat_placement="below", qat_visible=True)
        self.assertEqual(below["regions"]["qatBelow"], sl.Rect(0, 178, 1920, 30))
        self.assertEqual(below["regions"]["documentArea"], sl.Rect(0, 208, 1920, 802))

        tabs_only = sl.compute_shell_layout(1920, 1032, ribbon_mode="show-tabs-only")
        self.assertNotIn("ribbon", tabs_only["regions"])
        self.assertEqual(tabs_only["regions"]["documentArea"], sl.Rect(0, 78, 1920, 932))

        fullscreen = sl.compute_shell_layout(1920, 1032, ribbon_mode="full-screen-mode")
        self.assertNotIn("titlebar", fullscreen["regions"])
        self.assertEqual(fullscreen["regions"]["documentArea"], sl.Rect(0, 0, 1920, 1010))


class ShellBehaviourContractTests(unittest.TestCase):
    def test_titlebar_hit_boundary_separates_document_title_and_caption(self) -> None:
        doc_title = sl.Rect(287, 0, 134, 48)
        caption = sl.Rect(287, 0, 497, 48)
        self.assertEqual(sl.resolve_titlebar_hit(320, 20, doc_title, caption), "documentTitle")
        self.assertEqual(sl.resolve_titlebar_hit(421, 20, doc_title, caption), "caption")
        self.assertEqual(sl.resolve_titlebar_hit(700, 20, doc_title, caption), "caption")

    def test_shortcut_scope_preserves_ctrl_k_and_handles_alt_q_escape(self) -> None:
        self.assertEqual(sl.resolve_shortcut("Alt+Q")["owner"], "shell.titlebar.search")
        self.assertEqual(sl.resolve_shortcut("Escape", search_open=True)["action"], "close-search-return-focus")
        self.assertEqual(sl.resolve_shortcut("Alt+Space")["owner"], "shell.titlebar.systemMenu")
        ctrl_k = sl.resolve_shortcut("Ctrl+K", focus_scope="document")
        self.assertEqual(ctrl_k["owner"], "word.command.hyperlink")
        self.assertEqual(ctrl_k["action"], "insert-hyperlink")

    def test_qat_and_ribbon_preference_persistence_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pref_file = Path(tmp) / "shell-prefs.json"
            prefs = sl.ShellDisplayPreferences(ribbon_mode="show-tabs-only", qat_placement="below", qat_visible=True)
            prefs.hide_qat()
            reloaded = prefs.save_and_reload(pref_file)
            self.assertEqual(reloaded.ribbon_mode, "show-tabs-only")
            self.assertEqual(reloaded.qat_placement, "below")
            self.assertFalse(reloaded.qat_visible)
            reloaded.restore_qat()
            restored = reloaded.save_and_reload(pref_file)
            self.assertTrue(restored.qat_visible)

    def test_autosave_failure_never_reports_saved(self) -> None:
        local_model = sl.AutoSaveModel(preference_enabled=True, is_cloud_backed=False)
        ok, reason = local_model.evaluate_availability()
        self.assertFalse(ok)
        self.assertIn("Ctrl+S", reason)
        self.assertEqual(local_model.live_state, "unavailable")

        cloud_model = sl.AutoSaveModel(preference_enabled=True, is_cloud_backed=True, presence="collaborating")
        ok, _ = cloud_model.evaluate_availability()
        self.assertTrue(ok)
        self.assertEqual(cloud_model.title_badge(), "Saved")
        failure = cloud_model.record_save_failure("network timeout")
        self.assertEqual(failure["liveState"], "failed")
        self.assertNotEqual(cloud_model.title_badge(), "Saved")

    def test_message_bar_priority_and_protected_view_safety(self) -> None:
        bar = sl.MessageBarState()
        bar.push(sl.MessageNotice("information", "Updates available", "Learn More"))
        bar.push(sl.MessageNotice("protected-view", "File from Internet", "Enable Editing", policy_blocked=False))
        self.assertEqual(bar.active().variant, "protected-view")
        self.assertTrue(bar.protected_view)

        # Dismissing Protected View banner MUST NOT enable editing.
        bar.dismiss_active()
        self.assertTrue(bar.protected_view)
        self.assertEqual(bar.active().variant, "information")

        # Policy-blocked Protected View refuses Enable Editing.
        blocked = sl.MessageBarState()
        blocked.push(sl.MessageNotice("protected-view", "Blocked by policy", "Enable Editing", policy_blocked=True))
        self.assertFalse(blocked.invoke_primary_action())
        self.assertTrue(blocked.protected_view)
        self.assertIn("blocked by security policy", blocked.last_refusal)

        # Allowed Protected View transitions to editable only on explicit Enable Editing.
        allowed = sl.MessageBarState()
        allowed.push(sl.MessageNotice("protected-view", "File from Internet", "Enable Editing", policy_blocked=False))
        self.assertTrue(allowed.invoke_primary_action())
        self.assertFalse(allowed.protected_view)


if __name__ == "__main__":
    unittest.main()
