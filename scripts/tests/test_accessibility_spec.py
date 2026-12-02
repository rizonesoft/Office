# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Accessibility Chapter validator and behavioral models (D02 T02 §13)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "lib"))
import accessibility_spec as a11y
import ribbon_spec


class AccessibilitySpecTests(unittest.TestCase):
    def test_committed_accessibility_chapter_passes(self):
        self.assertEqual(a11y.validate_accessibility_spec(), [])

    def test_negative_missing_wcag_criterion_or_role_mapping_fails(self):
        spec = a11y.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "spec-no-247.md"
            p1.write_text(spec.replace("| `2.4.7` |", "| `9.9.9` |", 1), encoding="utf-8", newline="\n")
            probs1 = a11y.validate_accessibility_spec(spec_path=p1)
            self.assertTrue(any("2.4.7" in m for m in probs1), probs1)

            p2 = Path(tmp) / "spec-no-spinner-role.md"
            p2.write_text(spec.replace("| `spinner` | `Spinner` |", "| `removed_type` | `Spinner` |", 1),
                          encoding="utf-8", newline="\n")
            probs2 = a11y.validate_accessibility_spec(spec_path=p2)
            self.assertTrue(any("spinner" in m for m in probs2), probs2)

            # Quality finding 1: empty cells in a controlType mapping row must fail validation.
            empty_spinner = spec.replace(
                "| `spinner` | `Spinner` | `RangeValue`, `Value` | `spinbutton`, `aria-valuenow` | Associated label |",
                "| `spinner` | | | | |",
                1,
            )
            self.assertNotEqual(empty_spinner, spec)
            p3 = Path(tmp) / "spec-empty-spinner.md"
            p3.write_text(empty_spinner, encoding="utf-8", newline="\n")
            probs3 = a11y.validate_accessibility_spec(spec_path=p3)
            self.assertTrue(any("empty mapping cell" in m and "spinner" in m for m in probs3), probs3)

            # Completion gap 1: invalid ARIA role token in chapter row must fail validation.
            bad_role = spec.replace("`spinbutton`, `aria-valuenow`", "`notarole`, `aria-valuenow`", 1)
            self.assertNotEqual(bad_role, spec)
            p4 = Path(tmp) / "spec-bad-aria-role.md"
            p4.write_text(bad_role, encoding="utf-8", newline="\n")
            probs4 = a11y.validate_accessibility_spec(spec_path=p4)
            self.assertTrue(any("ARIA role for `spinner`" in m for m in probs4), probs4)

            # Reconciliation 1-3 gap 1: any substituted secondary ARIA token (malformed, digits, case, spaces, state-as-role, unbalanced) fails.
            for idx, bad_tok in enumerate(("notarole", "button2", "Button", "bad role", "aria-expanded")):
                bad_secondary = spec.replace("`button` + menu `button`", f"`button` + menu `{bad_tok}`", 1)
                self.assertNotEqual(bad_secondary, spec)
                p_bad = Path(tmp) / f"spec-bad-secondary-aria-{idx}.md"
                p_bad.write_text(bad_secondary, encoding="utf-8", newline="\n")
                probs_bad = a11y.validate_accessibility_spec(spec_path=p_bad)
                self.assertTrue(
                    any("ARIA tokens for `splitButton`" in m and bad_tok in m for m in probs_bad),
                    (bad_tok, probs_bad),
                )
            unbalanced = spec.replace("`button` + menu `button`", "`button` + menu `button", 1)
            p_unbal = Path(tmp) / "spec-unbalanced-aria.md"
            p_unbal.write_text(unbalanced, encoding="utf-8", newline="\n")
            probs_unbal = a11y.validate_accessibility_spec(spec_path=p_unbal)
            self.assertTrue(any("unbalanced backticks" in m and "splitButton" in m for m in probs_unbal), probs_unbal)

    def test_f6_cycling_wraparound_panes_and_overlay_focus_return(self):
        # 1. Normal Write window: document -> statusbar -> ribbon -> document (and Shift+F6 reverse).
        normal = a11y.FocusCycleModel()
        self.assertEqual(normal.active_cycle(), (
            "shell.region.documentArea", "shell.region.statusbar", "shell.region.ribbon"
        ))
        self.assertEqual(normal.press_f6(), "shell.region.statusbar")
        self.assertEqual(normal.active_element, "word.statusbar.left.page-number")
        self.assertEqual(normal.move_within_region(1), "word.statusbar.right.print-layout")
        self.assertEqual(normal.press_f6(), "shell.region.ribbon")
        self.assertEqual(normal.press_f6(), "shell.region.documentArea")
        self.assertEqual(normal.press_f6(reverse=True), "shell.region.ribbon")

        # 2. Write window with message bar and docked Navigation pane open.
        rich = a11y.FocusCycleModel(message_bar_open=True, open_panes=["word.panes.navigation"])
        self.assertEqual(rich.active_cycle(), (
            "shell.region.documentArea", "shell.region.statusbar", "shell.region.ribbon",
            "shell.region.messageBar", "word.panes.navigation",
        ))
        self.assertEqual(rich.press_f6(reverse=True), "word.panes.navigation")
        self.assertEqual(rich.active_element, "word.panes.navigation.headings")
        # Opening nested overlays: closing inner restores outer, and modal traps F6 until dismissed (finding 3).
        rich.open_overlay("outer.dialog", modal=True)
        self.assertEqual(rich.press_f6(), "outer.dialog")  # modal traps F6
        rich.open_overlay("inner.flyout", modal=True)
        self.assertEqual(rich.close_overlay(), ("outer.dialog", "outer.dialog.first"))
        self.assertEqual(rich.close_overlay(), ("word.panes.navigation", "word.panes.navigation.headings"))
        # Closing the active pane removes it from the cycle and returns focus cleanly to the document.
        rich.close_pane("word.panes.navigation")
        self.assertNotIn("word.panes.navigation", rich.active_cycle())
        self.assertEqual((rich.active_region, rich.active_element), ("shell.region.documentArea", "document.caret"))

    def test_keytips_and_collapsed_group_keyboard_access(self):
        kt = ribbon_spec.KeyTipModel(
            root_map={"H": "word.home", "JT": "word.table-design"},
            tab_maps={
                "word.home": {"Z1": "word.home.font", "V": "word.home.clipboard.paste"},
                "word.table-design": {"S": "word.table-design.table-style-options.header-row"},
            },
            collapsed_group_maps={"word.home.font": {"1": "word.home.font.bold"}},
        )
        kt.press_alt()
        self.assertEqual(kt.press_key("H"), "enter-tab:word.home")
        self.assertEqual(kt.press_key("Z"), "prefix:Z")
        self.assertEqual(kt.press_key("9"), "invalid")
        self.assertEqual(kt.invoked, [])
        self.assertEqual(kt.press_key("1"), "open-collapsed:word.home.font")
        self.assertEqual(kt.press_key("1"), "invoke:word.home.font.bold")
        self.assertEqual(kt.invoked, ["word.home.font.bold"])
        self.assertEqual(kt.focus_target, "document")

    def test_accessible_names_uia_aria_roles_states_and_decorative_nodes(self):
        schema = json.loads(a11y.DEFAULT_SCHEMA.read_text(encoding="utf-8"))
        schema_types = schema["$defs"]["record"]["properties"]["controlType"]["enum"]
        self.assertEqual(set(a11y.CONTROL_ACCESSIBILITY_MAP.keys()), set(schema_types))

        # Icon-only dialogLauncher requires explicit accessible name.
        launcher = a11y.build_accessible_node("dialogLauncher", control_id="word.home.font.font-fontdialog", label="Font Settings")
        self.assertEqual((launcher["uiaControlType"], launcher["ariaRole"], launcher["name"]), ("Button", "button", "Font Settings"))
        with self.assertRaises(ValueError):
            a11y.build_accessible_node("dialogLauncher", control_id="word.home.font.font-fontdialog", label="")

        # SplitButton exposes distinct primary button and "<label> options" menu button.
        split = a11y.build_accessible_node("splitButton", control_id="word.home.clipboard.paste", label="Paste", expanded=True)
        self.assertEqual(split["children"][0]["name"], "Paste")
        self.assertEqual(split["children"][1]["name"], "Paste options")
        self.assertIs(split["children"][1]["ariaExpanded"], True)

        # ToggleButton announces ariaPressed state change; disabled button announces ariaDisabled + reason.
        bold_off = a11y.build_accessible_node("toggleButton", control_id="word.home.font.bold", label="Bold", pressed=False)
        bold_on = a11y.build_accessible_node("toggleButton", control_id="word.home.font.bold", label="Bold", pressed=True)
        self.assertIs(bold_off["ariaPressed"], False)
        self.assertIs(bold_on["ariaPressed"], True)

        disabled = a11y.build_accessible_node(
            "button", control_id="word.home.font.clear-formatting", label="Clear Formatting",
            enabled=False, disabled_reason="Document is read-only",
        )
        self.assertIs(disabled["ariaDisabled"], True)
        self.assertEqual(disabled["disabledReason"], "Document is read-only")
        self.assertIn("ariaDescribedBy", disabled)
        # Completion gap 2: disabled interactive control omitting disabled_reason must be refused.
        with self.assertRaises(ValueError):
            a11y.build_accessible_node("button", control_id="word.home.font.clear-formatting", label="Clear Formatting", enabled=False)

        # Consistency finding: colorPicker emits valid 'button' role + grid popup child; tab emits ariaSelected.
        cp = a11y.build_accessible_node("colorPicker", control_id="word.home.font.font-color", label="Font Color", expanded=True)
        self.assertEqual(cp["ariaRole"], "button")
        self.assertEqual(cp["ariaHasPopup"], "grid")
        self.assertEqual(cp["children"][2]["ariaRole"], "grid")
        self.assertIs(cp["children"][2]["ariaHidden"], False)

        tab = a11y.build_accessible_node("tab", control_id="word.panes.navigation.headings", label="Headings", selected=True)
        self.assertEqual(tab["ariaRole"], "tab")
        self.assertIs(tab["ariaSelected"], True)

        # Decorative separator is hidden from assistive technology.
        sep = a11y.build_accessible_node("separator", control_id="word.menus.text-selected.separator", label="")
        self.assertIs(sep["isControlElement"], False)
        self.assertIs(sep["ariaHidden"], True)

    def test_shortcut_routing_ctrl_k_alt_q_and_user_remapping_persistence(self):
        router = a11y.ShortcutRouter.from_inventory()
        # Document-focused Ctrl+K invokes word.command.hyperlink; Alt+Q opens shell search.
        self.assertEqual(router.resolve("Ctrl+K", active_scopes=("document",))["owner"], "word.command.hyperlink")
        self.assertEqual(router.resolve("Alt+Q", active_scopes=("document",))["owner"], "shell.titlebar.search")
        # Scope precedence: table Tab wins over ribbon Tab when focus is in a table.
        self.assertEqual(router.resolve("Tab", active_scopes=("table", "document"))["scope"], "table")
        # Integration finding 2: Escape without pending chord returns dismiss-overlay; multi-key chord builds & cancels.
        self.assertEqual(router.resolve("Escape", active_scopes=("ribbon",))["action"], "dismiss-overlay")
        multi_router = a11y.ShortcutRouter([{"id": "word.shortcut.alt-h", "shortcut": "Alt, H", "scope": "ribbon", "target": "word.home"}])
        self.assertEqual(multi_router.resolve("Alt", active_scopes=("ribbon",))["action"], "pending-chord")
        self.assertEqual(multi_router.resolve("Escape", active_scopes=("ribbon",))["action"], "cancel-chord")
        self.assertEqual(multi_router.resolve("Alt", active_scopes=("ribbon",))["action"], "pending-chord")
        self.assertEqual(multi_router.resolve("H", active_scopes=("ribbon",))["owner"], "word.home")

        # Integration finding 1: assigning over occupied Ctrl+K is refused, preserving hyperlink invariant.
        ok_conflict, reason_conflict = router.assign_remap("document", "Ctrl+K", "word.command.bold")
        self.assertFalse(ok_conflict)
        self.assertIn("Conflict", reason_conflict)
        self.assertEqual(router.resolve("Ctrl+K", active_scopes=("document",))["owner"], "word.command.hyperlink")

        # Adversarial finding 1: tampered persisted override on reserved F6 is ignored on load and resolve.
        with tempfile.TemporaryDirectory() as tmp:
            tampered_file = Path(tmp) / "tampered.json"
            tampered_file.write_text(json.dumps({"overrides": {"document": {"F6": "word.command.bold"}}}), encoding="utf-8")
            loaded_tampered = a11y.ShortcutRemapStore.load(tampered_file)
            tampered_router = a11y.ShortcutRouter.from_inventory(remaps=loaded_tampered)
            self.assertNotEqual(tampered_router.resolve("F6", active_scopes=("document",))["owner"], "word.command.bold")

            remap_file = Path(tmp) / "word-shortcuts-overrides.json"
            store = a11y.ShortcutRemapStore()
            ok_res, _ = store.assign("document", "Alt+Q", "word.command.bold")
            self.assertFalse(ok_res)  # reserved shell shortcut refused
            ok_new, _ = store.assign("document", "Ctrl+Alt+B", "word.command.bold")
            ok_rem, _ = store.remove("document", "Ctrl+B")
            self.assertTrue(ok_new and ok_rem)
            store.save(remap_file)

            reloaded_store = a11y.ShortcutRemapStore.load(remap_file)
            reloaded_router = a11y.ShortcutRouter.from_inventory(remaps=reloaded_store)
            self.assertEqual(reloaded_router.resolve("Ctrl+Alt+B", active_scopes=("document",))["owner"], "word.command.bold")
            self.assertEqual(reloaded_router.resolve("Ctrl+B", active_scopes=("document",))["action"], "unbound")
            self.assertEqual(reloaded_router.resolve("Alt+Q", active_scopes=("document",))["owner"], "shell.titlebar.search")

            # Reset All restores original inventory bindings.
            reloaded_store.reset_all()
            self.assertEqual(reloaded_router.resolve("Ctrl+B", active_scopes=("document",))["owner"], "word.command.bold")

    def test_scaling_100_150_200_and_forced_colours_saved_theme_round_trip(self):
        for scale, expected_logical in ((100, 1920), (150, 1280), (200, 960)):
            res = a11y.evaluate_scaling_layout(scale)
            self.assertEqual(res["logicalWidth"], expected_logical)
            self.assertTrue(res["noClipping"], res)
            self.assertTrue(res["allKeyboardRoutesReachable"], res)
            self.assertTrue(res["focusRingValid"], res)
            self.assertEqual(res["highContrastFocusRole"], "Highlight")
        # At 200% (960 logical px), Font and Paragraph collapse via §4 and EVERY actual displaced command ID is invoked.
        s200 = a11y.evaluate_scaling_layout(200)
        self.assertEqual(s200["groupStates"]["Font"], "collapsed")
        self.assertEqual(s200["groupStates"]["Paragraph"], "collapsed")
        self.assertIn("word.home.font.bold", s200["invokedDisplacedIds"])
        self.assertIn("word.home.font.italic", s200["invokedDisplacedIds"])
        self.assertIn("word.home.paragraph.bullets", s200["invokedDisplacedIds"])
        self.assertGreaterEqual(s200["invokedDisplacedCount"], 30)

        # Completion gaps 3 & 7: omitting a single real displaced command route must fail reachability.
        s200_missing = a11y.evaluate_scaling_layout(200, omitted_keytip_ids=frozenset({"word.home.font.italic"}))
        self.assertFalse(s200_missing["allKeyboardRoutesReachable"])

        # Completion & Reconciliation gaps 4 & 8: real visible control labels are checked in 2D (width + wrapped line height).
        self.assertGreaterEqual(s200["checkedControlLabels"], 4)
        s200_clip_h = a11y.evaluate_scaling_layout(
            200, control_label_overrides={"word.home.clipboard.paste": "VeryLongUnclippedControlLabel"}
        )
        self.assertFalse(s200_clip_h["labelsFit"])
        self.assertFalse(s200_clip_h["noClipping"])
        self.assertTrue(any("word.home.clipboard.paste" in lbl for lbl in s200_clip_h["clippedLabels"]))
        # Multi-word vertical overflow: every word fits horizontally in 42 px, but wraps to > 2 lines exceeding 76 px height.
        s200_clip_v = a11y.evaluate_scaling_layout(
            200, control_label_overrides={"word.home.clipboard.paste": "Paste As Plain Text Now Please"}
        )
        self.assertFalse(s200_clip_v["labelsFit"])
        self.assertFalse(s200_clip_v["noClipping"])
        self.assertTrue(any("word.home.clipboard.paste" in lbl for lbl in s200_clip_v["clippedLabels"]))
        # Non-breaking spaces (\u00A0, \u2007, \u202F) stay unsplit as a single run and clip horizontally inside 42 px.
        for nbsp in ("\u00A0", "\u2007", "\u202F"):
            s200_clip_nbsp = a11y.evaluate_scaling_layout(
                200, control_label_overrides={"word.home.clipboard.paste": f"Paste{nbsp}Paste"}
            )
            self.assertFalse(s200_clip_nbsp["labelsFit"], repr(nbsp))
            self.assertFalse(s200_clip_nbsp["noClipping"], repr(nbsp))
            self.assertTrue(any("word.home.clipboard.paste" in lbl for lbl in s200_clip_nbsp["clippedLabels"]))

        # D02 T02 §23: Unicode breakable spaces (\u2003 EM SPACE, \u2009 THIN SPACE) permit wrapping on Paste at 200%.
        for bsp in ("\u2003", "\u2009"):
            s200_wrap_bsp = a11y.evaluate_scaling_layout(
                200, control_label_overrides={"word.home.clipboard.paste": f"Paste{bsp}Paste"}
            )
            self.assertTrue(s200_wrap_bsp["labelsFit"], (repr(bsp), s200_wrap_bsp["clippedLabels"]))
            self.assertTrue(s200_wrap_bsp["noClipping"], (repr(bsp), s200_wrap_bsp["clippedLabels"]))

        # Direct 2D box proofs for §23: separator width, 1-line vs 2-line wrap, and mandatory Unicode breaks.
        font_path = a11y.ROOT / "design" / "fonts" / "selawik" / "selawk.ttf"
        line_h = 15.96 * (11.0 / 12.0)
        ascii_w = a11y._measure_ttf_width_px("Paste Paste", font_path, 11.0)
        em_w = a11y._measure_ttf_width_px("Paste\u2003Paste", font_path, 11.0)
        self.assertGreater(em_w, ascii_w)
        # Box wide enough for 'Paste Paste' on 1 line, too narrow for 'Paste\u2003Paste' on 1 line, fits on 2 lines.
        mid_w = (ascii_w + em_w) / 2.0
        self.assertTrue(a11y._fits_text_box_2d("Paste Paste", mid_w, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        self.assertFalse(a11y._fits_text_box_2d("Paste\u2003Paste", mid_w, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        self.assertTrue(a11y._fits_text_box_2d("Paste\u2003Paste", mid_w, 2.0 * line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        # Narrow 42 px width with only 1 line of height must reject Paste\u2003Paste (proves it wraps rather than drops EM SPACE).
        self.assertFalse(a11y._fits_text_box_2d("Paste\u2003Paste", 42.0, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        # Round 1 finding 1: zero-width leading run (\u0300) must still charge following separator width before Paste.
        paste_w = a11y._measure_ttf_width_px("Paste", font_path, 11.0)
        self.assertFalse(a11y._fits_text_box_2d("\u0300\u2003Paste", paste_w + 0.1, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        self.assertTrue(a11y._fits_text_box_2d("\u0300\u2003Paste", paste_w + 0.1, 2.0 * line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        # Round 1 finding 2: consecutive EM SPACEs measure full separator run width, not only sep[0].
        self.assertFalse(a11y._fits_text_box_2d("Paste\u2003\u2003Paste", em_w, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        self.assertTrue(a11y._fits_text_box_2d("Paste\u2003\u2003Paste", em_w, 2.0 * line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True))
        # D02 T02 §25: all seven mandatory Unicode breaks plus CRLF (fixed tuple independent of MANDATORY_LINE_BREAKS)
        # require 2 lines even in a wide box and fail no-wrap; CRLF counts as a single break (fits in 2 lines).
        for sep in ("\n", "\r", "\r\n", "\v", "\f", "\u0085", "\u2028", "\u2029"):
            cap = f"Paste{sep}Paste"
            self.assertFalse(a11y._fits_text_box_2d(cap, 200.0, line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True), repr(sep))
            self.assertTrue(a11y._fits_text_box_2d(cap, 200.0, 2.0 * line_h + 1.0, font_path, 11.0, line_h, allow_wrap=True), repr(sep))
            self.assertFalse(a11y._fits_text_box_2d(cap, 200.0, 2.0 * line_h + 1.0, font_path, 11.0, line_h, allow_wrap=False), repr(sep))

        # Completion gaps 5 & 9: both 0 px and 4 px focus rings fail exact 2 px requirement even with Highlight intact.
        s200_ring0 = a11y.evaluate_scaling_layout(200, focus_ring_width_override_px=0.0)
        self.assertEqual(s200_ring0["highContrastFocusRole"], "Highlight")
        self.assertFalse(s200_ring0["focusRingValid"])
        s200_ring4 = a11y.evaluate_scaling_layout(200, focus_ring_width_override_px=4.0)
        self.assertFalse(s200_ring4["focusRingValid"])

        # Forced-colours round trip preserves saved theme preference and maps focus/selection/disabled tokens.
        rt = a11y.evaluate_forced_colours_round_trip("dark-gray", os_scheme="light")
        self.assertEqual(rt["before"]["activeTheme"], "dark-gray")
        self.assertEqual(rt["during"]["activeTheme"], "high-contrast")
        self.assertEqual(rt["during"]["savedPreference"], "dark-gray")
        self.assertEqual(rt["after"]["activeTheme"], "dark-gray")
        self.assertEqual((rt["focusRole"], rt["selectionBg"], rt["selectionFg"], rt["disabledFg"]),
                         ("Highlight", "Highlight", "HighlightText", "GrayText"))


if __name__ == "__main__":
    unittest.main()
