# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Shell Layout Chapter, SVG diagram and behavioural contracts (D02 T02 §3)."""
from __future__ import annotations

import json
from pathlib import Path
import re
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

    def test_exact_id_match_rejects_omitted_parent_id_when_child_remains(self) -> None:
        # Removing exact `shell.search.suggestedActions` while child `shell.search.suggestedActions.print` stays MUST fail.
        altered = re.sub(
            r"(?<![A-Za-z0-9._-])shell\.search\.suggestedActions(?![A-Za-z0-9._-])",
            "shell.search.removed",
            self.spec_text,
        )
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("shell.search.suggestedActions" in p for p in problems), problems)

    def test_missing_per_app_override_id_fails(self) -> None:
        altered = self.spec_text.replace("excel.shell.tabrow.comments", "excel.shell.tabrow.removed")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("excel.shell.tabrow.comments" in p for p in problems), problems)

    def test_missing_outlook_variant_fails(self) -> None:
        altered = self.spec_text.replace("Outlook Compose", "Mail Window")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("Outlook Compose" in p for p in problems), problems)

    def test_missing_svg_region_or_removed_rect_or_wrong_geometry_fails(self) -> None:
        altered_svg = self.svg_text.replace('id="region-messageBar"', 'id="region-other"')
        problems = sl.validate_shell_spec(
            self.spec_text, altered_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("region-messageBar" in p for p in problems), problems)

        no_rects_svg = re.sub(r"<rect\b[^>]*/>", "", self.svg_text)
        problems_no_rects = sl.validate_shell_spec(
            self.spec_text, no_rects_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("missing <rect> geometry" in p for p in problems_no_rects), problems_no_rects)

        shifted_dock_svg = self.svg_text.replace(
            '<rect x="800" y="105" width="160" height="400"',
            '<rect x="700" y="105" width="260" height="400"',
        )
        problems_shifted = sl.validate_shell_spec(
            self.spec_text, shifted_dock_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("region-taskPaneDock" in p and "<rect>" in p for p in problems_shifted), problems_shifted)

    def test_svg_raw_hex_attribute_or_stale_token_hex_fails(self) -> None:
        raw_hex_svg = self.svg_text.replace('fill="var(--shell-accent-fill)"', 'fill="#1e4fc2"')
        problems_raw = sl.validate_shell_spec(
            self.spec_text, raw_hex_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("raw hex literal" in p for p in problems_raw), problems_raw)

        stale_hex_svg = self.svg_text.replace(
            "--shell-accent-fill: #1e4fc2;",
            "--shell-accent-fill: #112233;",
        )
        problems_stale = sl.validate_shell_spec(
            self.spec_text, stale_hex_svg, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("--shell-accent-fill" in p for p in problems_stale), problems_stale)

    def test_missing_word_pane_citation_fails(self) -> None:
        altered = self.spec_text.replace("word.panes.format-shape", "word.panes.removed")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("word.panes.format-shape" in p for p in problems), problems)

    def test_missing_required_behavioural_state_fails(self) -> None:
        altered = self.spec_text.replace("disconnected", "offline-only")
        problems = sl.validate_shell_spec(
            altered, self.svg_text, self.chrome_records, self.tokens_data, self.panes_records
        )
        self.assertTrue(any("disconnected" in p for p in problems), problems)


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
        mid = sl.compute_shell_layout(1024, 768, left_pane_width=350, right_pane_width=350)
        self.assertEqual(mid["searchMode"], "full-box")
        self.assertGreaterEqual(mid["regions"]["documentArea"].width, sl.MIN_DOCUMENT_WIDTH)
        self.assertGreaterEqual(mid["regions"]["leftPane"].width, sl.MIN_PANE_WIDTH)
        self.assertGreaterEqual(mid["regions"]["rightPane"].width, sl.MIN_PANE_WIDTH)
        self.assertEqual(mid["stackedPanes"], [])

        # Unequal panes at 800px (left=350, right=211): MUST reclaim from left so document stays >= 360px.
        unequal = sl.compute_shell_layout(800, 1032, left_pane_width=350, right_pane_width=211)
        self.assertEqual(unequal["searchMode"], "compact-icon")
        self.assertEqual(unequal["regions"]["leftPane"].width, 229)
        self.assertEqual(unequal["regions"]["rightPane"].width, 211)
        self.assertEqual(unequal["regions"]["documentArea"].width, 360)

        # At 760px: 760 - 360 = 400px < 422px -> right pane tab-stacks.
        tight = sl.compute_shell_layout(760, 600, left_pane_width=320, right_pane_width=320)
        self.assertEqual(tight["stackedPanes"], ["right"])
        self.assertNotIn("rightPane", tight["regions"])
        self.assertGreaterEqual(tight["regions"]["documentArea"].width, sl.MIN_DOCUMENT_WIDTH)

    def test_open_pane_uses_default_width_token_from_tokens_json(self) -> None:
        tokens = json.loads(sl.TOKENS_PATH.read_text(encoding="utf-8"))
        opened = sl.compute_shell_layout(1920, 1032, right_pane_open=True, tokens_data=tokens)
        self.assertEqual(opened["regions"]["rightPane"].width, 320)
        self.assertEqual(opened["regions"]["documentArea"].width, 1600)

        # Mutate size.taskPaneDefaultWidth in memory to prove compute_shell_layout reads the token directly.
        tokens["size"]["taskPaneDefaultWidth"]["$value"] = {"value": 340, "unit": "px"}
        mutated = sl.compute_shell_layout(1920, 1032, right_pane_open=True, tokens_data=tokens)
        self.assertEqual(mutated["regions"]["rightPane"].width, 340)
        self.assertEqual(mutated["regions"]["documentArea"].width, 1580)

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

    def test_shortcut_scope_preserves_ctrl_k_and_search_keyboard_execution(self) -> None:
        self.assertEqual(sl.resolve_shortcut("Alt+Q")["owner"], "shell.titlebar.search")
        self.assertEqual(sl.resolve_shortcut("Escape", search_open=True)["action"], "close-search-return-focus")
        self.assertEqual(sl.resolve_shortcut("Alt+Space")["owner"], "shell.titlebar.systemMenu")
        ctrl_k = sl.resolve_shortcut("Ctrl+K", focus_scope="document")
        self.assertEqual(ctrl_k["owner"], "word.command.hyperlink")
        self.assertEqual(ctrl_k["action"], "insert-hyperlink")

        # Alt+Q -> ArrowDown -> one Enter invokes enabled shell command exactly once and returns focus.
        flyout = sl.SearchFlyoutModel(prior_focus="document")
        flyout.open([
            sl.SearchResultItem("shell.search.suggestedActions.word-count", "Word Count", enabled=False),
            sl.SearchResultItem("shell.search.suggestedActions.print", "Print", enabled=True),
        ])
        self.assertFalse(flyout.activate_selected())
        self.assertEqual(flyout.executed, [])
        self.assertTrue(flyout.is_open)

        flyout.move_selection(1)
        self.assertTrue(flyout.activate_selected())
        self.assertEqual(flyout.executed, ["shell.search.suggestedActions.print"])
        self.assertFalse(flyout.is_open)
        self.assertEqual(flyout.active_focus, "document")

        # Escape closes without executing and returns focus.
        flyout.open([sl.SearchResultItem("shell.search.suggestedActions.print", "Print", enabled=True)])
        flyout.cancel()
        self.assertFalse(flyout.is_open)
        self.assertEqual(flyout.active_focus, "document")
        self.assertEqual(len(flyout.executed), 1)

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

    def test_autosave_failure_survives_availability_refresh_and_presence_transitions(self) -> None:
        local_model = sl.AutoSaveModel(preference_enabled=True, is_cloud_backed=False)
        ok, reason = local_model.evaluate_availability()
        self.assertFalse(ok)
        self.assertIn("Ctrl+S", reason)
        self.assertEqual(local_model.live_state, "unavailable")

        cloud_model = sl.AutoSaveModel(preference_enabled=True, is_cloud_backed=True)
        ok, _ = cloud_model.evaluate_availability()
        self.assertTrue(ok)
        self.assertEqual(cloud_model.title_badge(), "Saved")
        cloud_model.begin_save()
        self.assertEqual(cloud_model.title_badge(), "Saving...")
        failure = cloud_model.record_save_failure("network timeout")
        self.assertEqual(failure["liveState"], "failed")
        # Refreshing availability or toggling offline/online MUST NOT clear a failed save back to Saved.
        cloud_model.evaluate_availability()
        self.assertEqual(cloud_model.live_state, "failed")
        cloud_model.is_cloud_backed = False
        cloud_model.evaluate_availability()
        self.assertEqual(cloud_model.live_state, "unavailable")
        cloud_model.is_cloud_backed = True
        cloud_model.evaluate_availability()
        self.assertEqual(cloud_model.live_state, "failed")
        self.assertEqual(cloud_model.title_badge(), "Save failed")
        # Only an explicit successful save clears the failed state.
        cloud_model.record_save_success()
        self.assertEqual(cloud_model.title_badge(), "Saved")

        # Presence transitions: alone -> collaborating -> disconnected -> collaborating -> alone.
        self.assertEqual(cloud_model.presence_indicator(), {"state": "alone", "showPeerAvatars": False, "offlineWarning": False})
        cloud_model.set_presence("collaborating")
        self.assertEqual(cloud_model.presence_indicator(), {"state": "collaborating", "showPeerAvatars": True, "offlineWarning": False})
        cloud_model.set_presence("disconnected")
        self.assertEqual(cloud_model.presence_indicator(), {"state": "disconnected", "showPeerAvatars": False, "offlineWarning": True})
        cloud_model.set_presence("collaborating")
        self.assertTrue(cloud_model.presence_indicator()["showPeerAvatars"])
        with self.assertRaises(ValueError):
            cloud_model.set_presence("unknown")

    def test_message_bar_document_policy_latch_and_backstage_enable_editing(self) -> None:
        # Pushing an unblocked notice before a policy-blocked notice MUST NOT allow bypassing policy.
        mixed = sl.MessageBarState()
        pv1_id = mixed.push(sl.MessageNotice("protected-view", "File from Internet", "Enable Editing", policy_blocked=False))
        mixed.push(sl.MessageNotice("protected-view", "Blocked by policy", "Enable Editing", policy_blocked=True))
        self.assertFalse(mixed.invoke_primary_action(pv1_id))
        self.assertTrue(mixed.protected_view)
        self.assertIn("blocked by security policy", mixed.last_refusal)

        # Dismissing Protected View banner MUST NOT enable editing, but Backstage enable_editing() can still unlock.
        bar = sl.MessageBarState()
        bar.push(sl.MessageNotice("information", "Updates available", "Learn More"))
        bar.push(sl.MessageNotice("protected-view", "File from Internet", "Enable Editing", policy_blocked=False))
        self.assertEqual(bar.active().variant, "protected-view")
        bar.dismiss_active()
        self.assertTrue(bar.protected_view)
        self.assertEqual(bar.active().variant, "information")
        # Backstage Info invokes document-level enable_editing() even with no Protected View banner left in queue.
        self.assertTrue(bar.enable_editing())
        self.assertFalse(bar.protected_view)

    def test_ordinary_notice_triggers_outcomes_and_priority_transitions(self) -> None:
        # Exercise failure, cancellation, success and dismissal on every ordinary variant (error, warning, information).
        for variant, msg, label in (
            ("error", "Sign-in expired", "Re-auth"),
            ("warning", "Macros disabled", "Enable Content"),
            ("information", "Updates available", "Learn More"),
        ):
            bar = sl.MessageBarState()
            notice = sl.MessageNotice(variant, msg, label)
            nid = bar.push(notice)
            self.assertEqual(bar.active().variant, variant)
            self.assertFalse(bar.invoke_primary_action(nid, action_succeeded=False))
            self.assertEqual(bar.active(), notice)
            self.assertFalse(bar.invoke_primary_action(nid, cancelled=True))
            self.assertEqual(bar.active(), notice)
            self.assertTrue(bar.invoke_primary_action(nid, action_succeeded=True))
            self.assertIsNone(bar.active())

            bar2 = sl.MessageBarState()
            bar2.push(notice)
            bar2.dismiss_active()
            self.assertIsNone(bar2.active())

        # Priority order plus originating-notice isolation: failed/cancelled warning outcome after Protected View
        # arrives MUST NOT disable Protected View or mutate state.
        race = sl.MessageBarState()
        warn = sl.MessageNotice("warning", "Macros disabled", "Enable Content")
        pv = sl.MessageNotice("protected-view", "File from Internet", "Enable Editing", policy_blocked=False)
        warn_id = race.push(warn)
        pv_id = race.push(pv)
        self.assertEqual(race.active_id(), pv_id)
        self.assertFalse(race.invoke_primary_action(warn_id, action_succeeded=False))
        self.assertFalse(race.invoke_primary_action(warn_id, cancelled=True))
        self.assertTrue(race.protected_view)
        self.assertEqual(race.active_id(), pv_id)
        # Delivering a failed outcome against pv_id also preserves Protected View.
        self.assertFalse(race.invoke_primary_action(pv_id, action_succeeded=False))
        self.assertTrue(race.protected_view)
        # Completing warn_id removes only warn_id and leaves Protected View intact.
        self.assertTrue(race.invoke_primary_action(warn_id, action_succeeded=True))
        self.assertTrue(race.protected_view)
        self.assertEqual(race.active_id(), pv_id)

        # Successive occurrences with identical fields have distinct notice_ids: delivering a delayed outcome
        # for a dismissed warning MUST NOT dismiss a freshly queued identical warning.
        dup = sl.MessageBarState()
        old_id = dup.push(sl.MessageNotice("warning", "Macros disabled", "Enable Content"))
        dup.dismiss_active()
        new_id = dup.push(sl.MessageNotice("warning", "Macros disabled", "Enable Content"))
        self.assertNotEqual(old_id, new_id)
        self.assertFalse(dup.invoke_primary_action(old_id, action_succeeded=True))
        self.assertEqual(dup.active_id(), new_id)
        self.assertTrue(dup.invoke_primary_action(new_id, action_succeeded=True))
        self.assertIsNone(dup.active())


if __name__ == "__main__":
    unittest.main()
