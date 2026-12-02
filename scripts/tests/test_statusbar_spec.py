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

    def test_exact_ribbon_zoom_command_citation_rejects_suffix_mutation(self) -> None:
        altered = self.spec_text.replace("word.view.zoom.zoom", "word.view.zoom.zoom-missing")
        probs = sb.validate_statusbar_spec(altered, self.statusbar_records, self.chrome_records, self.tokens_data)
        self.assertTrue(any("word.view.zoom.zoom" in p for p in probs), probs)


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

    def test_layout_reference_matches_all_16_captured_bounds_and_displaced_fallbacks(self) -> None:
        fhd = sb.compute_statusbar_layout(1920, self.statusbar_records, tokens_data=self.tokens_data)
        self.assertEqual(fhd["bar"].height, 22)
        self.assertEqual(fhd["displaced"], [])
        # All 16 captured statusItem rectangles at 1920px must match design/inventory/word/statusbar.json to 0 px.
        for rec in self.statusbar_records:
            if rec.get("kind") == "statusItem":
                b = rec["bounds"]
                self.assertEqual(
                    fhd["items"][rec["id"]],
                    sb.BarRect(b["x"], b["y"], b["width"], b["height"]),
                    rec["id"],
                )
        self.assertEqual(fhd["rightZone"].x, 1441)

        # Turning off View Shortcuts removes all 3 view buttons from layout and frees space at narrow widths.
        prefs = sb.StatusBarPreferences(self.initial_checks)
        prefs.toggle("View Shortcuts")
        filtered = sb.compute_statusbar_layout(1920, self.statusbar_records, preferences=prefs, tokens_data=self.tokens_data)
        for vid in ("word.statusbar.right.read-mode", "word.statusbar.right.print-layout", "word.statusbar.right.web-layout"):
            self.assertNotIn(vid, filtered["items"])
        self.assertGreater(filtered["rightZone"].x, fhd["rightZone"].x)

        expected_destinations = {
            "word.statusbar.right.display-settings": "word.options.display",
            "word.statusbar.right.focus": "word.view.immersive.focus",
            "word.statusbar.right.read-mode": "word.view.views.read-mode",
            "word.statusbar.right.print-layout": "word.view.views.print-layout",
            "word.statusbar.right.web-layout": "word.view.views.web-layout",
            "word.statusbar.right.zoom-out": "word.shortcut.zoom-out",
            "word.statusbar.right.zoom": "word.view.zoom.zoom",
            "word.statusbar.right.zoom-in": "word.shortcut.zoom-in",
            "word.statusbar.left.accessibility-checker": (
                "word.review.accessibility.check-accessibility.check-accessibility"
            ),
            "word.statusbar.left.macro-recording": "word.view.macros.macros.record-macro",
            "word.statusbar.left.text-predictions": "word.options.advanced",
            "word.statusbar.left.language": "word.review.language.language.set-proofing-language",
            "word.statusbar.left.coauthoring-mode": "shell.titlebar.autosave",
            "word.statusbar.left.word-count": "word.review.proofing.word-count",
            "word.statusbar.left.page-number": "word.panes.navigation",
            "word.statusbar.left.formatted-page-number": "word.panes.navigation",
            "word.statusbar.left.section": "word.panes.navigation",
            "word.statusbar.left.vertical-page-position": "word.dialogs.page-setup",
            "word.statusbar.left.line-number": "word.dialogs.find-and-replace",
            "word.statusbar.left.column": "word.dialogs.find-and-replace",
            "word.statusbar.left.character-count-with-spaces": "word.review.proofing.word-count",
            "word.statusbar.left.track-changes": "word.review.tracking.track-changes",
            "word.statusbar.left.overtype": "word.options.advanced",
        }

        for narrow_w in (800, 600):
            narrow = sb.compute_statusbar_layout(narrow_w, self.statusbar_records, tokens_data=self.tokens_data)
            self.assertTrue(narrow["displaced"], f"expected displacement at {narrow_w}px")
            self.assertEqual(narrow["displaced"][0], "word.statusbar.right.display-settings")
            self.assertIn("word.statusbar.right.zoom-2", narrow["items"])
            # Every displaced item resolves through search_displaced_actions and executes its independent destination.
            for disp_id in narrow["displaced"]:
                self.assertIn(disp_id, expected_destinations)
                fb = narrow["displacedFallbacks"][disp_id]
                hits = sb.search_displaced_actions(fb["searchQuery"])
                self.assertTrue(hits and hits[0]["itemId"] == disp_id, (disp_id, hits))
                flyout = sl.SearchFlyoutModel(prior_focus="document")
                flyout.open([
                    sl.SearchResultItem(h["targetCommand"], h["searchQuery"], enabled=True)
                    for h in hits
                ])
                self.assertTrue(flyout.activate_selected())
                self.assertEqual(flyout.executed, [expected_destinations[disp_id]])
            # Negative check: unknown query yields zero results.
            self.assertEqual(sb.search_displaced_actions("Nonexistent Command"), [])
            # Mutating a returned fallback dict MUST NOT corrupt subsequent layout calls.
            narrow["displacedFallbacks"]["word.statusbar.right.display-settings"]["searchQuery"] = "tampered"
            narrow_again = sb.compute_statusbar_layout(narrow_w, self.statusbar_records, tokens_data=self.tokens_data)
            self.assertEqual(
                narrow_again["displacedFallbacks"]["word.statusbar.right.display-settings"]["searchQuery"],
                "Display Settings",
            )

            ordered = sorted(narrow["items"].items(), key=lambda kv: kv[1].x)
            for (_, a), (_, b) in zip(ordered, ordered[1:]):
                self.assertLessEqual(a.x + a.width, b.x)

        # Customized bar narrow-window regression: enabling Line Number and narrowing to 600px displaces it
        # with a resolvable search query ("Line Number") that activates word.dialogs.find-and-replace via flyout.
        custom_prefs = sb.StatusBarPreferences(self.initial_checks)
        custom_prefs.toggle("Line Number")
        narrow_custom = sb.compute_statusbar_layout(
            600, self.statusbar_records, preferences=custom_prefs, tokens_data=self.tokens_data
        )
        self.assertIn("word.statusbar.left.line-number", narrow_custom["displaced"])
        ln_fb = narrow_custom["displacedFallbacks"]["word.statusbar.left.line-number"]
        ln_hits = sb.search_displaced_actions(ln_fb["searchQuery"])
        self.assertEqual(ln_hits[0]["itemId"], "word.statusbar.left.line-number")
        custom_flyout = sl.SearchFlyoutModel(prior_focus="document")
        custom_flyout.open([
            sl.SearchResultItem(h["targetCommand"], h["searchQuery"], enabled=True)
            for h in ln_hits
        ])
        self.assertTrue(custom_flyout.activate_selected())
        self.assertEqual(custom_flyout.executed, ["word.dialogs.find-and-replace"])

    def test_all_28_customize_entries_affect_visibility_and_persist_across_restart(self) -> None:
        # Every one of the 28 captured menu items must be mapped (none silently ignored).
        all_labels = set(self.initial_checks)
        self.assertEqual(len(all_labels), 28)
        self.assertEqual(set(sb.MENU_TO_BAR_ITEMS) | set(sb.CONDITIONAL_STATE_ITEMS), all_labels)

        prefs = sb.StatusBarPreferences(self.initial_checks)
        # Toggle Line Number (initially unchecked) on -> appears immediately in preferences AND in layout.
        self.assertNotIn("word.statusbar.left.line-number", prefs.visible_bar_ids())
        prefs.toggle("Line Number")
        self.assertIn("word.statusbar.left.line-number", prefs.visible_bar_ids())
        layout_with_line = sb.compute_statusbar_layout(1920, self.statusbar_records, preferences=prefs, tokens_data=self.tokens_data)
        self.assertIn("word.statusbar.left.line-number", layout_with_line["items"])

        # Conditional items: Permissions (unchecked) + Signatures (checked).
        prefs.toggle("Permissions")
        prefs.set_document_state("Permissions", True)
        self.assertIn("state:Permissions", prefs.visible_bar_ids())
        self.assertNotIn("state:Signatures", prefs.visible_bar_ids())
        prefs.set_document_state("Signatures", True)
        self.assertIn("state:Signatures", prefs.visible_bar_ids())

        # Keyboard open, toggle View Shortcuts off, close, persist atomically and restart.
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
            self.assertTrue(restarted.checks["Line Number"])
            # After reload, Line Number still receives a visible layout rectangle.
            reloaded_layout = sb.compute_statusbar_layout(1920, self.statusbar_records, preferences=restarted, tokens_data=self.tokens_data)
            self.assertIn("word.statusbar.left.line-number", reloaded_layout["items"])
            restarted.open_menu()
            self.assertTrue(restarted.toggle("View Shortcuts"))
            for vid in ("word.statusbar.right.read-mode", "word.statusbar.right.print-layout", "word.statusbar.right.web-layout"):
                self.assertIn(vid, restarted.visible_bar_ids())
            restarted.close_menu()

        self.assertEqual(sl.resolve_shortcut("Alt+Q")["owner"], "shell.titlebar.search")
        self.assertEqual(sl.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"], "word.command.hyperlink")

    def test_zoom_boundaries_malformed_huge_input_fit_modes_and_view_eligibility(self) -> None:
        z = sb.ZoomController()
        self.assertEqual(z.percent, 100)
        self.assertEqual(z.step_in(), 110)
        self.assertEqual(z.step_out(), 100)
        self.assertEqual(z.set_slider(101), 100)
        self.assertEqual(z.set_slider(5), 10)
        self.assertEqual(z.set_slider(650), 500)

        # Entry point 1: status bar percentage button -> malformed ("125%%"), huge ("9"*5000), out-of-range refused safely.
        self.assertTrue(z.open_dialog(entry_point="word.statusbar.right.zoom-2"))
        for bad_input in ("9", "501", "125%%", "abc", "9" * 5000):
            self.assertFalse(z.apply_dialog_entry(bad_input), bad_input)
            self.assertTrue(z.dialog_open)
            self.assertTrue(z.dialog_error)
        z.cancel_dialog()
        self.assertFalse(z.dialog_open)
        self.assertEqual(z.percent, 500)

        # Successful apply from status bar percentage button.
        self.assertTrue(z.open_dialog(entry_point="word.statusbar.right.zoom-2"))
        self.assertTrue(z.apply_dialog_entry("125%"))
        self.assertFalse(z.dialog_open)
        self.assertEqual(z.percent, 125)

        # Entry point 2: ribbon View > Zoom (word.view.zoom.zoom) refuses unresolved fit mode, applies all 4 resolved fit modes.
        self.assertTrue(z.open_dialog(entry_point="word.view.zoom.zoom"))
        self.assertFalse(z.apply_dialog_fit_mode("page-width", computed_percent=None))
        self.assertTrue(z.dialog_open)
        self.assertEqual(z.percent, 125)
        self.assertIsNone(z.fit_mode)
        z.cancel_dialog()

        for mode, resolved_pct in (("page-width", 142), ("text-width", 168), ("whole-page", 64), ("many-pages", 45)):
            self.assertTrue(z.open_dialog(entry_point="word.view.zoom.zoom"))
            self.assertTrue(z.apply_dialog_fit_mode(mode, computed_percent=resolved_pct))
            self.assertEqual(z.synced_controls(), {"sliderPercent": resolved_pct, "buttonLabel": f"{resolved_pct}%", "fitMode": mode})

        # Read Mode disables Zoom dialog (per design/inventory/word/ribbon.json).
        self.assertEqual(z.set_view("read-mode"), "read-mode")
        self.assertFalse(z.open_dialog(entry_point="word.view.zoom.zoom"))
        self.assertFalse(z.dialog_open)
        self.assertIn("unavailable", z.dialog_error)
        self.assertEqual(z.set_view("print-layout"), "print-layout")
        self.assertTrue(z.open_dialog(entry_point="word.view.zoom.zoom"))
        z.cancel_dialog()

    def test_coauthoring_mode_narrow_fallback_and_local_file_refusal(self) -> None:
        # Visible 1920px status bar button exposes live availability and tooltip reason through compute_statusbar_layout.
        local_autosave = sl.AutoSaveModel(is_cloud_backed=False)
        fhd_local = sb.compute_statusbar_layout(
            1920, self.statusbar_records, tokens_data=self.tokens_data, autosave_model=local_autosave
        )
        local_btn = fhd_local["itemStates"]["word.statusbar.left.coauthoring-mode"]
        self.assertFalse(local_btn["enabled"])
        self.assertIn("connected cloud document", str(local_btn["disabledReason"]))

        cloud_autosave = sl.AutoSaveModel(is_cloud_backed=True)
        fhd_cloud = sb.compute_statusbar_layout(
            1920, self.statusbar_records, tokens_data=self.tokens_data, autosave_model=cloud_autosave
        )
        cloud_btn = fhd_cloud["itemStates"]["word.statusbar.left.coauthoring-mode"]
        self.assertTrue(cloud_btn["enabled"])
        self.assertEqual(cloud_btn["disabledReason"], "")

        # Default search context (no document argument) matches AutoSaveModel()'s local-file default (disabled).
        default_results = sb.build_displaced_search_results("Coauthoring")
        self.assertEqual(len(default_results), 1)
        self.assertFalse(default_results[0].enabled)
        self.assertIn("connected cloud document", default_results[0].disabled_reason)

        # At 200px, Coauthoring Mode yields and must remain reachable via Alt+Q using shell.titlebar.autosave.
        narrow = sb.compute_statusbar_layout(200, self.statusbar_records, tokens_data=self.tokens_data)
        self.assertIn("word.statusbar.left.coauthoring-mode", narrow["displaced"])

        # Cloud/shared document: Alt+Q search result is enabled and executes shell.titlebar.autosave.
        cloud_results = sb.build_displaced_search_results("Coauthoring", autosave_model=cloud_autosave)
        self.assertEqual(len(cloud_results), 1)
        self.assertTrue(cloud_results[0].enabled)
        self.assertEqual(cloud_results[0].disabled_reason, "")
        cloud_flyout = sl.SearchFlyoutModel(prior_focus="document")
        cloud_flyout.open(cloud_results)
        self.assertTrue(cloud_flyout.activate_selected())
        self.assertEqual(cloud_flyout.executed, ["shell.titlebar.autosave"])

        # Live re-evaluation on activation: open while cloud-backed, then switch the same model to local before Enter.
        live_model = sl.AutoSaveModel(is_cloud_backed=True)
        live_results = sb.build_displaced_search_results("Coauthoring", autosave_model=live_model)
        self.assertTrue(live_results[0].enabled)
        live_flyout = sl.SearchFlyoutModel(prior_focus="document")
        live_flyout.open(live_results)
        live_model.is_cloud_backed = False
        self.assertFalse(live_flyout.activate_selected())
        self.assertEqual(live_flyout.executed, [])
        self.assertFalse(live_results[0].enabled)
        self.assertIn("connected cloud document", live_results[0].disabled_reason)

        # Local non-cloud file: Alt+Q search result matches the visible button's disabled reason; Enter is a no-op.
        local_results = sb.build_displaced_search_results("Coauthoring", autosave_model=local_autosave)
        self.assertEqual(len(local_results), 1)
        self.assertFalse(local_results[0].enabled)
        self.assertEqual(local_results[0].disabled_reason, local_btn["disabledReason"])
        local_flyout = sl.SearchFlyoutModel(prior_focus="document")
        local_flyout.open(local_results)
        self.assertFalse(local_flyout.activate_selected())
        self.assertEqual(local_flyout.executed, [])

        # Negative validation: unknown targetCommand on a non-Coauthoring fallback AND Share target on Coauthoring.
        spec_text = sb.SPEC_PATH.read_text(encoding="utf-8")
        chrome_records = json.loads(sb.CHROME_PATH.read_text(encoding="utf-8"))
        bad_unknown = {k: dict(v) for k, v in sb.DISPLACED_FALLBACKS.items()}
        bad_unknown["word.statusbar.right.display-settings"]["targetCommand"] = "word.nonexistent.command"
        unknown_problems = sb.validate_statusbar_spec(
            spec_text, self.statusbar_records, chrome_records, self.tokens_data, fallbacks=bad_unknown
        )
        self.assertTrue(any("unknown targetCommand" in p for p in unknown_problems), unknown_problems)

        bad_share = {k: dict(v) for k, v in sb.DISPLACED_FALLBACKS.items()}
        bad_share["word.statusbar.left.coauthoring-mode"]["targetCommand"] = "shell.tabrow.share.share"
        share_problems = sb.validate_statusbar_spec(
            spec_text, self.statusbar_records, chrome_records, self.tokens_data, fallbacks=bad_share
        )
        self.assertTrue(any("shell.titlebar.autosave" in p for p in share_problems), share_problems)


if __name__ == "__main__":
    unittest.main()
