# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Ribbon Component Chapter validator and behavioral models (D02 T02 §4)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "lib"))
import ribbon_spec as rs
import shell_layout


class RibbonSpecTests(unittest.TestCase):
    def test_committed_ribbon_chapter_and_measurements_pass(self):
        self.assertEqual(rs.validate_ribbon_spec(), [])

    def test_negative_missing_control_type_or_tab_or_width_fails(self):
        spec = rs.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "spec-no-spinner.md"
            p1.write_text(spec.replace("`spinner`", "`spin_removed`"), encoding="utf-8", newline="\n")
            probs1 = rs.validate_ribbon_spec(spec_path=p1)
            self.assertTrue(any("spinner" in m for m in probs1), probs1)

            p2 = Path(tmp) / "spec-no-tab.md"
            p2.write_text(spec.replace("`word.table-design`", "`word.removed`"), encoding="utf-8", newline="\n")
            probs2 = rs.validate_ribbon_spec(spec_path=p2)
            self.assertTrue(any("word.table-design" in m for m in probs2), probs2)

            p3 = Path(tmp) / "spec-bad-width.md"
            p3.write_text(spec.replace("479 px", "999 px"), encoding="utf-8", newline="\n")
            probs3 = rs.validate_ribbon_spec(spec_path=p3)
            self.assertTrue(any("Home/Styles@1920" in m for m in probs3), probs3)

            # Round 1 finding 7: swapping Clipboard (84 px) and Font (312 px) in the 1920 px column must fail.
            swapped = spec.replace(
                "| Clipboard | `84 px` (`large`) |",
                "| Clipboard | `312 px` (`large`) |",
                1,
            ).replace(
                "| Font | `312 px` (`large`) |",
                "| Font | `84 px` (`large`) |",
                1,
            )
            p4 = Path(tmp) / "spec-swapped-cells.md"
            p4.write_text(swapped, encoding="utf-8", newline="\n")
            probs4 = rs.validate_ribbon_spec(spec_path=p4)
            self.assertTrue(any("Home/Clipboard@1920" in m for m in probs4), probs4)
            self.assertTrue(any("Home/Font@1920" in m for m in probs4), probs4)

            # Completion gap 1 & 3: removing or substituting one visible control while keeping width/state intact fails.
            removed_ctrl = spec.replace("`word.insert.pages.blank-page`, ", "", 1)
            p5 = Path(tmp) / "spec-removed-ctrl.md"
            p5.write_text(removed_ctrl, encoding="utf-8", newline="\n")
            probs5 = rs.validate_ribbon_spec(spec_path=p5)
            self.assertTrue(any("visible controls mismatch for Insert/Pages@1920" in m for m in probs5), probs5)

            sub_ctrl = spec.replace(
                "- **Home `1920 px` (48 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.cut`",
                "- **Home `1920 px` (48 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.copy`",
                1,
            )
            self.assertNotEqual(sub_ctrl, spec)
            p6 = Path(tmp) / "spec-sub-ctrl.md"
            p6.write_text(sub_ctrl, encoding="utf-8", newline="\n")
            probs6 = rs.validate_ribbon_spec(spec_path=p6)
            self.assertTrue(any("visible controls mismatch for Home/Clipboard@1920" in m for m in probs6), probs6)

            # D02 T02 §22: duplicate (tab, group, width) segment (even identical valid copy) must fail.
            home_prefix = "- **Home `1920 px` (48 direct controls):** "
            home_line = next(line for line in spec.splitlines() if line.startswith(home_prefix))
            first_seg = home_line[len(home_prefix):].split(";", 1)[0].strip()
            dup_grp_line = home_prefix + first_seg + "; " + home_line[len(home_prefix):]
            dup_grp = spec.replace(home_line, dup_grp_line, 1)
            self.assertNotEqual(dup_grp, spec)
            p7 = Path(tmp) / "spec-dup-group.md"
            p7.write_text(dup_grp, encoding="utf-8", newline="\n")
            probs7 = rs.validate_ribbon_spec(spec_path=p7)
            self.assertTrue(
                any("duplicate visible-controls group" in m and "Home/Clipboard@1920" in m for m in probs7),
                probs7,
            )

            # D02 T02 §22: duplicate (tab, width) row with disjoint groups must fail independently of group check.
            rest_segs = home_line[len(home_prefix):].split(";", 1)[1].strip()
            split_rows = f"{home_prefix}{first_seg}\n{home_prefix}{rest_segs}"
            dup_row = spec.replace(home_line, split_rows, 1)
            self.assertNotEqual(dup_row, spec)
            p8 = Path(tmp) / "spec-dup-row.md"
            p8.write_text(dup_row, encoding="utf-8", newline="\n")
            probs8 = rs.validate_ribbon_spec(spec_path=p8)
            self.assertTrue(
                any("duplicate visible-controls row" in m and "Home@1920" in m for m in probs8),
                probs8,
            )
            self.assertFalse(any("duplicate visible-controls group" in m for m in probs8), probs8)
            # Round 1 finding 1: duplicate diagnostics must still fire even when measurements_path is missing.
            missing_meas = Path(tmp) / "does-not-exist.json"
            probs7_no_meas = rs.validate_ribbon_spec(spec_path=p7, measurements_path=missing_meas)
            self.assertTrue(
                any("duplicate visible-controls group" in m and "Home/Clipboard@1920" in m for m in probs7_no_meas),
                probs7_no_meas,
            )
            probs8_no_meas = rs.validate_ribbon_spec(spec_path=p8, measurements_path=missing_meas)
            self.assertTrue(
                any("duplicate visible-controls row" in m and "Home@1920" in m for m in probs8_no_meas),
                probs8_no_meas,
            )

    def test_scaling_solver_matches_live_measurements_transitions_overflow_and_restore(self):
        meas = json.loads(rs.DEFAULT_MEASUREMENTS.read_text(encoding="utf-8"))
        for tab_name, specs in (("Home", rs.WORD_HOME_SCALE_SPECS), ("Insert", rs.WORD_INSERT_SCALE_SPECS)):
            for w_entry in meas["tabs"][tab_name]["widths"]:
                w_px = w_entry["requestedWidth"]
                expected = {g["label"]: g["state"] for g in w_entry["groups"]}
                solved = rs.solve_ribbon_layout(specs, w_px)
                self.assertEqual(solved.states_by_label(), expected, (tab_name, w_px))
                self.assertFalse(solved.has_overflow_chevron)
                self.assertLessEqual(solved.total_visible_width, solved.available_width)

        # Threshold +/- 1 around the Styles collapse transition on Home (sum=1726, reserve=180 -> threshold=1906).
        wide = rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 1906)
        narrow = rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 1905)
        self.assertEqual(wide.states_by_label()["Styles"], "large")
        self.assertEqual(narrow.states_by_label()["Styles"], "collapsed")

        # Round 1 finding 6: at 1400 px (available 1220), tier 30 breaks ties right-to-left: Paragraph before Font.
        mid = rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 1400)
        self.assertEqual(mid.states_by_label()["Paragraph"], "medium")
        self.assertEqual(mid.states_by_label()["Font"], "large")

        # Round 1 finding 4: Assistance stays 58 px at 800 px (intentional 21 px improvement over Word's 79 px).
        home_800 = {g.label: g.width for g in rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 800).visible_groups}
        self.assertEqual(home_800["Assistance"], 58)

        # Extreme narrow width where even all-collapsed groups overflow: zero clipping + keyboard route.
        tiny = rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 420)
        self.assertTrue(tiny.has_overflow_chevron)
        self.assertTrue(tiny.overflow_groups)
        self.assertLessEqual(tiny.total_visible_width + 24, tiny.available_width)
        for ov in tiny.overflow_groups:
            self.assertIn("OverflowChevron", ov.keyboard_route)

        # Growing the window back to 1920 restores every group to large with zero overflow.
        restored = rs.solve_ribbon_layout(rs.WORD_HOME_SCALE_SPECS, 1920)
        self.assertFalse(restored.has_overflow_chevron)
        self.assertTrue(all(g.state == "large" for g in restored.visible_groups))

    def test_split_button_and_dialog_launcher_contracts(self):
        paste = rs.SplitButtonModel(
            control_id="word.home.clipboard.paste",
            command_id="Paste",
            menu_items=("Keep Source Formatting", "Merge Formatting", "Keep Text Only"),
        )
        self.assertTrue(paste.click_primary())
        self.assertEqual(paste.invocations, ["Paste"])
        self.assertFalse(paste.menu_open)
        self.assertTrue(paste.click_dropdown_arrow())
        self.assertTrue(paste.menu_open)
        self.assertEqual(paste.invocations, ["Paste"])  # arrow opens menu without invoking
        paste.press_escape()
        self.assertFalse(paste.menu_open)
        self.assertEqual(paste.focus_target, "word.home.clipboard.paste")

        # Verify every mapped dialogLauncher target exists in dialogs.json or panes.json.
        dialogs = {r["id"] for r in json.loads(rs.DEFAULT_WORD_DIALOGS.read_text(encoding="utf-8"))}
        panes = {r["id"] for r in json.loads(rs.DEFAULT_WORD_PANES.read_text(encoding="utf-8"))}
        known_targets = dialogs | panes
        for lid, target in rs.DIALOG_LAUNCHER_TARGETS.items():
            self.assertIn(target, known_targets, (lid, target))
            launcher = rs.DialogLauncherModel(lid, target)
            self.assertEqual(launcher.activate(), target)
            self.assertTrue(launcher.dialog_open)
            self.assertEqual(launcher.dismiss(), lid)
            self.assertFalse(launcher.dialog_open)

    def test_gallery_multi_item_preview_escape_rollback_and_keyboard_commit(self):
        gal = rs.GalleryModel(
            gallery_id="word.home.styles.styles",
            items=("word.home.styles.styles.normal", "word.home.styles.styles.heading-1", "word.home.styles.styles.heading-2"),
            committed_style="word.home.styles.styles.normal",
            selection_range=(4, 18),
        )
        gal.open_dropdown()
        gal.hover_item("word.home.styles.styles.heading-1")
        self.assertEqual(gal.rendered_style, "word.home.styles.styles.heading-1")
        gal.hover_item("word.home.styles.styles.heading-2")
        self.assertEqual(gal.rendered_style, "word.home.styles.styles.heading-2")
        gal.press_escape()
        # Escape cancels both previews without mutating committed style, selection, or undo stack.
        self.assertEqual(gal.committed_style, "word.home.styles.styles.normal")
        self.assertEqual(gal.rendered_style, "word.home.styles.styles.normal")
        self.assertEqual(gal.selection_range, (4, 18))
        self.assertEqual(gal.undo_units, [])
        self.assertEqual(gal.focus_target, "document")

        # Keyboard select Heading 1 and commit once as one undoable unit.
        gal.open_dropdown()
        self.assertEqual(gal.move_keyboard(1), "word.home.styles.styles.heading-1")
        self.assertTrue(gal.commit_focused())
        self.assertEqual(gal.committed_style, "word.home.styles.styles.heading-1")
        self.assertEqual(gal.selection_range, (4, 18))
        self.assertEqual(gal.focus_target, "document")
        self.assertEqual(gal.undo_units, [("apply-style", "word.home.styles.styles.normal", "word.home.styles.styles.heading-1")])

    def test_contextual_tabs_and_keytips_collapsed_overflow_and_escape(self):
        ctx = rs.ContextualTabModel()
        ctx.select_tab("word.layout")
        shown = ctx.update_selection_context("table-selection")
        self.assertEqual(shown, ("word.table-design", "word.table-layout"))
        ctx.select_tab("word.table-layout")
        self.assertEqual(ctx.active_tab, "word.table-layout")
        # Losing table selection removes contextual tabs, restores last non-contextual tab, keeps document focus.
        self.assertEqual(ctx.update_selection_context(None), ())
        self.assertEqual(ctx.active_sets, [])
        self.assertEqual(ctx.active_tab, "word.layout")
        self.assertEqual(ctx.focus_target, "document")

        kt = rs.KeyTipModel(
            root_map={"H": "word.home", "JT": "word.table-design"},
            tab_maps={"word.home": {"Z1": "word.home.font", "OV": "ribbon.overflow", "1": "word.home.font.bold"}},
            collapsed_group_maps={"word.home.font": {"1": "word.home.font.bold"}},
            overflow_map={"AD": "word.home.add-ins.add-ins"},
        )
        # Multi-character prefix + invalid continuation + Escape at each layer.
        kt.press_alt()
        self.assertEqual(kt.press_key("J"), "prefix:J")
        self.assertEqual(kt.press_key("X"), "invalid")
        self.assertEqual(kt.refusals, 1)
        self.assertEqual(kt.invoked, [])
        self.assertEqual(kt.press_escape(), "clear-prefix:root")
        self.assertEqual(kt.press_key("H"), "enter-tab:word.home")
        # Resolve KeyTip inside a collapsed group.
        self.assertEqual(kt.press_key("Z"), "prefix:Z")
        self.assertEqual(kt.press_key("1"), "open-collapsed:word.home.font")
        self.assertEqual(kt.press_escape(), "back-to-tab")
        # Resolve KeyTip inside Simplified overflow and complete invocation.
        self.assertEqual(kt.press_key("O"), "prefix:O")
        self.assertEqual(kt.press_key("V"), "open-overflow")
        self.assertEqual(kt.press_key("A"), "prefix:A")
        self.assertEqual(kt.press_key("D"), "invoke:word.home.add-ins.add-ins")
        self.assertEqual(kt.invoked, ["word.home.add-ins.add-ins"])
        self.assertEqual(kt.focus_target, "document")
        self.assertEqual(kt.layer, "inactive")

    def test_simplified_ribbon_exact_partition_and_persistence(self):
        word_ribbon = json.loads(rs.DEFAULT_WORD_RIBBON.read_text(encoding="utf-8"))
        tabs = [r["id"] for r in word_ribbon if r.get("kind") in ("tab", "contextualTab")]
        self.assertEqual(len(tabs), 27)
        for tid in tabs:
            part = rs.derive_simplified_tab(tid, word_ribbon)
            combined = part["primary"] + part["overflow"]
            self.assertEqual(len(combined), len(set(combined)), tid)
            self.assertEqual(set(combined), set(part["allOrdered"]), tid)
            # Both primary and overflow preserve relative inventory order.
            order_idx = {cid: i for i, cid in enumerate(part["allOrdered"])}
            self.assertEqual(part["primary"], sorted(part["primary"], key=lambda c: order_idx[c]))
            self.assertEqual(part["overflow"], sorted(part["overflow"], key=lambda c: order_idx[c]))

        with tempfile.TemporaryDirectory() as tmp:
            pref_file = Path(tmp) / "word-ribbon-prefs.json"
            prefs = rs.RibbonLayoutPreferences("write", ribbon_layout="classic", ribbon_mode="show-tabs-only", qat_visible=False)
            prefs.set_layout("simplified")
            self.assertEqual((prefs.ribbon_mode, prefs.qat_visible), ("show-tabs-only", False))
            prefs.save(pref_file)
            reloaded = rs.RibbonLayoutPreferences.load(pref_file, "write")
            self.assertEqual(reloaded.ribbon_layout, "simplified")
            self.assertEqual((reloaded.ribbon_mode, reloaded.qat_visible), ("show-tabs-only", False))
            reloaded.set_layout("classic")
            reloaded.save(pref_file)
            self.assertEqual(rs.RibbonLayoutPreferences.load(pref_file, "write").ribbon_layout, "classic")

    def test_shared_command_state_ctrl_k_qat_pinning_and_undo_redo_history(self):
        reg = rs.RibbonCommandRegistry()
        reg.register(rs.CommandState("word.home.font.bold", "Bold", enabled=False, unavailable_reason="Document is read-only"))
        ok_r, reason_r = reg.invoke("ribbon", "word.home.font.bold")
        ok_q, reason_q = reg.invoke("qat", "word.home.font.bold")
        flyout = shell_layout.SearchFlyoutModel(prior_focus="document")
        flyout.open([reg.as_search_result("word.home.font.bold")])
        ok_s = flyout.activate_selected()
        self.assertFalse(ok_r)
        self.assertFalse(ok_q)
        self.assertFalse(ok_s)
        self.assertEqual(reason_r, "Document is read-only")
        self.assertEqual(reason_q, reason_r)
        self.assertEqual(flyout.results[0].disabled_reason, reason_r)
        self.assertEqual(reg.invocations, [])
        self.assertEqual(flyout.executed, [])
        # Document Ctrl+K always resolves to Insert Hyperlink.
        self.assertEqual(shell_layout.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"], "word.command.hyperlink")

        # QAT pinning: pin, unpin, empty-list persistence (Round 1 finding 3), and fresh-load read-back.
        with tempfile.TemporaryDirectory() as tmp:
            qat_file = Path(tmp) / "qat-pins.json"
            qat = rs.QatPinStore()
            self.assertTrue(qat.pin("word.home.font.bold"))
            self.assertTrue(qat.pin("word.home.font.italic"))
            self.assertTrue(qat.unpin("shell.qat.save"))
            qat.save(qat_file)
            loaded_qat = rs.QatPinStore.load(qat_file)
            self.assertEqual(loaded_qat.pinned, ["shell.qat.undo", "shell.qat.redo", "word.home.font.bold", "word.home.font.italic"])
            # Unpinning every command persists [] and reloads as [] rather than restoring defaults.
            empty_qat = rs.QatPinStore([])
            self.assertEqual(empty_qat.pinned, [])
            empty_qat.save(qat_file)
            self.assertEqual(rs.QatPinStore.load(qat_file).pinned, [])
            # Round 1 finding 1: concurrent saves use unique temp files and leave no stray .tmp files.
            for idx in range(5):
                rs.QatPinStore([f"cmd.{idx}"]).save(qat_file)
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

        # Undo/Redo history: Repeat vs Redo vs disabled, Backspace Repeat (finding 2), O(delta) storage (finding 8).
        hist = rs.UndoRedoHistory("")
        self.assertEqual(hist.redo_primary_mode(), ("Can't Repeat", False, "Nothing to redo or repeat"))
        self.assertFalse(hist.invoke_redo_primary())
        hist.apply_edit("Type A", "A")
        self.assertEqual(hist.redo_primary_mode()[0], "Repeat")
        self.assertTrue(hist.invoke_redo_primary())  # repeats "A" -> "AA"
        self.assertEqual(hist.document_text, "AA")
        hist.apply_edit("Type B", "AAB")
        # Preview 2-step undo then cancel: document and both stacks unchanged.
        self.assertEqual(hist.preview_undo(2), "A")
        self.assertEqual(hist.rendered_text, "A")
        hist.cancel_preview()
        self.assertEqual(hist.document_text, "AAB")
        self.assertEqual(len(hist.undo_stack), 3)
        self.assertEqual(len(hist.redo_stack), 0)
        # Commit 2-step undo -> "A", primary redo button switches to "Redo".
        self.assertTrue(hist.commit_undo_count(2))
        self.assertEqual(hist.document_text, "A")
        self.assertEqual(hist.redo_primary_mode()[0], "Redo")
        self.assertEqual(len(hist.redo_stack), 2)
        # Commit 1-step redo -> "AA", then a new edit invalidates the remaining redo branch.
        self.assertTrue(hist.invoke_redo_primary())
        self.assertEqual(hist.document_text, "AA")
        self.assertEqual(len(hist.redo_stack), 1)
        hist.apply_edit("Type C", "AAC")
        self.assertEqual(hist.redo_stack, [])

        # Round 1 finding 2: Repeat after Backspace deletes another character ("abc" -> "ab" -> "a").
        del_hist = rs.UndoRedoHistory("abc")
        del_hist.apply_edit("Backspace", "ab")
        self.assertTrue(del_hist.invoke_redo_primary())
        self.assertEqual(del_hist.document_text, "a")
        self.assertTrue(del_hist.commit_undo_count(2))
        self.assertEqual(del_hist.document_text, "abc")

        # Round 1 finding 8: O(delta) undo storage stores only changed spans, not full document snapshots.
        big_hist = rs.UndoRedoHistory("x" * 10000)
        for ch in "abcdefghij":
            big_hist.apply_op(rs.UndoOp("Type", len(big_hist.document_text), "", ch))
        stored_chars = sum(len(op.removed) + len(op.inserted) for op in big_hist.undo_stack)
        self.assertEqual(stored_chars, 10)
        self.assertTrue(big_hist.commit_undo_count(10))
        self.assertEqual(len(big_hist.document_text), 10000)


if __name__ == "__main__":
    unittest.main()
