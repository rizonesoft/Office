# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for Word Surface Chapter, Write mockup, overlay review, and sign-off (D02 T02 §7)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import word_surface_spec as ws


class WordSurfaceSpecTests(unittest.TestCase):
    def test_committed_word_surface_and_mockup_pass_pre_or_post_signoff(self):
        # Allow pending sign-off only when Write row is still pending Round 1; once approved, strict check passes too.
        spec_text = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        is_pending = "| Write | pending |" in spec_text
        self.assertEqual(
            ws.validate_word_surface_spec(require_approved_signoff=not is_pending),
            [],
        )

    def test_contextual_tab_activation_and_ribbon_inventory_mutations(self):
        # P2 #1: Table Design unavailable outside a table; available when in_table=True.
        ctx = ws.ContextualTabStateModel()
        self.assertFalse(ctx.is_tab_available("word.table-design"))
        self.assertFalse(ctx.is_tab_available("word.table-layout"))
        ctx.set_context(in_table=True)
        self.assertTrue(ctx.is_tab_available("word.table-design"))
        self.assertTrue(ctx.is_tab_available("word.table-layout"))
        ctx.set_context(in_table=False)
        self.assertFalse(ctx.is_tab_available("word.table-design"))

        # Moving a control to the wrong group must fail ribbon inventory validation.
        records = json.loads(ws.DEFAULT_RIBBON.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(records)
        for rec in mutated:
            if rec.get("id") == "word.home.font.bold":
                rec["parent"] = "word.home.clipboard"
                break
        probs = ws.validate_word_ribbon_inventory(ribbon_records=mutated)
        self.assertTrue(any("word.home.font.bold" in m and "moved outside parent" in m for m in probs), probs)

    def test_panes_missing_child_and_wrong_opener_fail(self):
        # P2 #2: missing pane child or wrong opener in ## Word must fail.
        spec = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            bad_child = spec.replace("`word.panes.navigation.search-document`, ", "", 1)
            self.assertNotEqual(bad_child, spec)
            p1 = Path(tmp) / "spec-missing-child.md"
            p1.write_text(bad_child, encoding="utf-8", newline="\n")
            probs1 = ws.validate_word_panes_inventory(spec_path=p1)
            self.assertTrue(any("word.panes.navigation.search-document" in m for m in probs1), probs1)

            bad_opener = spec.replace(
                "opened by `word.view.show.navigation-pane`",
                "opened by `word.home.editing.find`",
                1,
            )
            self.assertNotEqual(bad_opener, spec)
            p2 = Path(tmp) / "spec-wrong-opener.md"
            p2.write_text(bad_opener, encoding="utf-8", newline="\n")
            probs2 = ws.validate_word_panes_inventory(spec_path=p2)
            self.assertTrue(any("word.panes.navigation" in m and "wrong opener" in m for m in probs2), probs2)

    def test_word_views_distinct_canvas_and_return_from_focus_and_immersive_reader(self):
        # P2 #3: Draft vs Print Layout distinction and return-to-prior-view from Focus and Immersive Reader.
        ctrl = ws.WordViewController("print-layout")
        pl = ctrl.profile()
        self.assertTrue(pl.shows_pages)
        self.assertTrue(pl.shows_headers_footers)
        self.assertEqual(pl.hidden_regions, ())

        dr = ctrl.enter("draft")
        self.assertFalse(dr.shows_pages)
        self.assertFalse(dr.shows_headers_footers)
        self.assertIn("v-ruler", dr.hidden_regions)
        self.assertNotEqual(dr.canvas_mode, pl.canvas_mode)

        foc = ctrl.enter("focus")
        self.assertIn("ribbon", foc.hidden_regions)
        self.assertIn("statusbar", foc.hidden_regions)
        self.assertEqual(ctrl.exit_current().name, "Draft")

        imm = ctrl.enter("immersive-reader")
        self.assertIn("word.immersive-reader", imm.contextual_tabs)
        self.assertEqual(ctrl.exit_current().name, "Draft")

    def test_dialogs_wrong_opener_wrong_tab_and_missing_field_fail(self):
        # P2 #4: wrong opener, field under wrong tab, and missing setting must fail.
        spec = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            bad_op = spec.replace(
                "`word.dialogs.font` (opened by `word.home.font.font-fontdialog`)",
                "`word.dialogs.font` (opened by `word.home.clipboard.paste`)",
                1,
            )
            self.assertNotEqual(bad_op, spec)
            p1 = Path(tmp) / "spec-bad-dlg-opener.md"
            p1.write_text(bad_op, encoding="utf-8", newline="\n")
            probs1 = ws.validate_word_dialogs_inventory(spec_path=p1)
            self.assertTrue(any("word.dialogs.font" in m and "opener" in m for m in probs1), probs1)

        dlgs = json.loads(ws.DEFAULT_DIALOGS.read_text(encoding="utf-8"))
        # Move a setting under the wrong tab
        moved = copy.deepcopy(dlgs)
        for r in moved:
            if r.get("id") == "word.dialogs.font.font.strikethrough":
                r["parent"] = "word.dialogs.font.advanced"
                break
        probs_tab = ws.validate_word_dialogs_inventory(dialogs_records=moved)
        self.assertTrue(any("word.dialogs.font.font.strikethrough" in m and "wrong tab" in m for m in probs_tab), probs_tab)

        # Drop one setting
        dropped = [r for r in dlgs if r.get("id") != "word.dialogs.font.font.strikethrough"]
        probs_miss = ws.validate_word_dialogs_inventory(dialogs_records=dropped)
        self.assertTrue(any("expected 259 dialog settings" in m for m in probs_miss), probs_miss)

    def test_write_mockup_missing_visible_content_fails_even_with_intact_region_rects(self):
        # P2 #5: removing required visible content while preserving outer 1920x1080 region rects must fail.
        svg = ws.DEFAULT_MOCKUP.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            no_page = svg.replace('id="canvas-letter-page"', 'id="removed-page"', 1)
            p1 = Path(tmp) / "write-no-page.svg"
            p1.write_text(no_page, encoding="utf-8", newline="\n")
            probs1 = ws.validate_write_mockup(mockup_path=p1)
            self.assertTrue(any("canvas-letter-page" in m for m in probs1), probs1)

            no_group = svg.replace('data-group-label="Styles"', 'data-group-label="Removed"', 1)
            p2 = Path(tmp) / "write-no-styles.svg"
            p2.write_text(no_group, encoding="utf-8", newline="\n")
            probs2 = ws.validate_write_mockup(mockup_path=p2)
            self.assertTrue(any("Styles" in m for m in probs2), probs2)

    def test_mockup_review_rejects_missing_region_and_three_pixel_shift_in_either_direction(self):
        # P2 #6: missing region or +/- 3 px edge shift must fail.
        spec = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            # +3 px shift
            plus3 = spec.replace(
                "| Write | `shell.region.ribbon` | `0, 78, 1920, 100` | `0, 78, 1920, 100` | `0 px` |",
                "| Write | `shell.region.ribbon` | `0, 81, 1920, 100` | `0, 78, 1920, 100` | `3 px` |",
                1,
            )
            p1 = Path(tmp) / "spec-plus3.md"
            p1.write_text(plus3, encoding="utf-8", newline="\n")
            probs1 = ws.validate_mockup_review(spec_path=p1)
            self.assertTrue(any("exceeds 2 px" in m for m in probs1), probs1)

            # -3 px shift (negative recorded delta must also fail)
            minus3 = spec.replace(
                "| Write | `shell.region.ribbon` | `0, 78, 1920, 100` | `0, 78, 1920, 100` | `0 px` |",
                "| Write | `shell.region.ribbon` | `0, 75, 1920, 100` | `0, 78, 1920, 100` | `-3 px` |",
                1,
            )
            p2 = Path(tmp) / "spec-minus3.md"
            p2.write_text(minus3, encoding="utf-8", newline="\n")
            probs2 = ws.validate_mockup_review(spec_path=p2)
            self.assertTrue(any("exceeds 2 px" in m or "abs max" in m for m in probs2), probs2)

            # Missing region row
            missing_reg = spec.replace(
                "| Write | `shell.region.statusbar` | `0, 1058, 1920, 22` | `0, 1058, 1920, 22` | `0 px` |\n",
                "",
                1,
            )
            p3 = Path(tmp) / "spec-missing-reg.md"
            p3.write_text(missing_reg, encoding="utf-8", newline="\n")
            probs3 = ws.validate_mockup_review(spec_path=p3)
            self.assertTrue(any("missing Write row for `shell.region.statusbar`" in m for m in probs3), probs3)

    def test_signoff_rejects_needs_attention_verdict_and_superseded_svg_sha(self):
        # P2 #7: needs-attention verdict or superseded SVG digest must fail strict sign-off check.
        spec = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            rec_bad = Path(tmp) / "review-needs-attention.md"
            rec_bad.write_text("## Round 1: astra\n\nOVERALL: needs-attention\n", encoding="utf-8")
            rec_ok = Path(tmp) / "review-approve.md"
            rec_ok.write_text("## Round 1: astra\n\nOVERALL: approve\n", encoding="utf-8")

            # Replace Write sign-off row with approved text pointing to needs-attention record -> must fail
            import hashlib, re
            cur_sha12 = hashlib.sha256(ws.DEFAULT_MOCKUP.read_bytes()).hexdigest()[:12]
            approved_row = f"| Write | 2026-12-02 | astra (codex) | approve | `{cur_sha12}` | `docs/reviews/02-interface/D02-T02-s7.md` |"
            spec_with_app = re.sub(r"(?m)^\| Write \|[^\n]+D02-T02-s7\.md` \|$", approved_row, spec)
            p_spec = Path(tmp) / "spec-app.md"
            p_spec.write_text(spec_with_app, encoding="utf-8", newline="\n")

            probs_na = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_bad, require_approved=True)
            self.assertTrue(any("no approved verdict" in m for m in probs_na), probs_na)

            # Valid approved record passes
            probs_ok = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_ok, require_approved=True)
            self.assertEqual(probs_ok, [])

            # Superseded SVG digest fails even with approved record
            stale_row = approved_row.replace(f"`{cur_sha12}`", "`000000000000`")
            p_stale = Path(tmp) / "spec-stale.md"
            p_stale.write_text(spec_with_app.replace(approved_row, stale_row), encoding="utf-8", newline="\n")
            probs_stale = ws.validate_signoff(spec_path=p_stale, review_record_path=rec_ok, require_approved=True)
            self.assertTrue(any("superseded SVG" in m for m in probs_stale), probs_stale)


if __name__ == "__main__":
    unittest.main()
