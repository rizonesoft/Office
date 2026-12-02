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

        # Round 1 finding 5: reassigning a menuItem to an unrelated control OR swapping sibling menuItem order fails.
        mut_menu_parent = copy.deepcopy(records)
        first_menu = next(r for r in mut_menu_parent if r.get("kind") == "menuItem")
        first_menu["parent"] = "word.home.font.bold"
        probs_mp = ws.validate_word_ribbon_inventory(ribbon_records=mut_menu_parent)
        self.assertTrue(any("reassigned outside parent" in m for m in probs_mp), probs_mp)

        mut_menu_order = copy.deepcopy(records)
        by_p: dict[str, list[dict]] = {}
        for r in mut_menu_order:
            if r.get("kind") == "menuItem":
                by_p.setdefault(r["parent"], []).append(r)
        pair = next(v for v in by_p.values() if len(v) >= 2)
        pair[0]["order"], pair[1]["order"] = pair[1]["order"], pair[0]["order"]
        probs_mo = ws.validate_word_ribbon_inventory(ribbon_records=mut_menu_order)
        self.assertTrue(any("menuItem sibling order mismatch" in m for m in probs_mo), probs_mo)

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

            # Round 1 finding 7: swapping Font (469x545) and Paragraph (445x585) sizes must fail per-row check.
            swapped_dlg = spec.replace("| `word.dialogs.font` | `469x545` |", "| `word.dialogs.font` | `445x585` |", 1).replace(
                "| `word.dialogs.paragraph` | `445x585` |", "| `word.dialogs.paragraph` | `469x545` |", 1
            )
            self.assertNotEqual(swapped_dlg, spec)
            p_swap = Path(tmp) / "spec-swapped-dlg.md"
            p_swap.write_text(swapped_dlg, encoding="utf-8", newline="\n")
            probs_swap = ws.validate_word_dialogs_inventory(spec_path=p_swap)
            self.assertTrue(any("word.dialogs.font" in m and "469x545" in m for m in probs_swap), probs_swap)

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

            # Round 1 finding 6: empty <g data-group-label="Styles"> with no drawable children must fail.
            import re as _re
            empty_grp = _re.sub(
                r'<g id="home-group-4"[^>]*data-group-label="Styles">.*?</g>',
                '<g id="home-group-4" data-inventory-id="word.home.styles" data-group-label="Styles"></g>',
                svg,
                count=1,
                flags=_re.DOTALL,
            )
            self.assertNotEqual(empty_grp, svg)
            p3 = Path(tmp) / "write-empty-styles.svg"
            p3.write_text(empty_grp, encoding="utf-8", newline="\n")
            probs3 = ws.validate_write_mockup(mockup_path=p3)
            self.assertTrue(any("empty visible Home ribbon group 'Styles'" in m for m in probs3), probs3)

            # Round 1 finding 4: unclipped or 820 px short Letter page must fail.
            short_page = svg.replace('width="816" height="1056"', 'width="816" height="820"')
            self.assertNotEqual(short_page, svg)
            p4 = Path(tmp) / "write-short-page.svg"
            p4.write_text(short_page, encoding="utf-8", newline="\n")
            probs4 = ws.validate_write_mockup(mockup_path=p4)
            self.assertTrue(any("816x1056" in m for m in probs4), probs4)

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
                "| Write | `shell.region.statusbar` | `0, 1010, 1920, 22` | `0, 1010, 1920, 22` | `0 px` |\n",
                "",
                1,
            )
            p3 = Path(tmp) / "spec-missing-reg.md"
            p3.write_text(missing_reg, encoding="utf-8", newline="\n")
            probs3 = ws.validate_mockup_review(spec_path=p3)
            self.assertTrue(any("missing Write row for `shell.region.statusbar`" in m for m in probs3), probs3)

            # Round 1 finding 3: copying fabricated coords into both columns must fail against chrome.json / write.svg.
            fab = spec.replace(
                "| Write | `shell.region.statusbar` | `0, 1010, 1920, 22` | `0, 1010, 1920, 22` | `0 px` |",
                "| Write | `shell.region.statusbar` | `0, 1058, 1920, 22` | `0, 1058, 1920, 22` | `0 px` |",
                1,
            )
            p4 = Path(tmp) / "spec-fab.md"
            p4.write_text(fab, encoding="utf-8", newline="\n")
            probs4 = ws.validate_mockup_review(spec_path=p4)
            self.assertTrue(any("chrome.json" in m and "statusbar" in m for m in probs4), probs4)

    def test_signoff_rejects_needs_attention_verdict_and_superseded_svg_sha(self):
        # P2 #7 + Round 1 #1 + Completion #3: reject Plan-only approve, wrong record path, Completion-only verdict, and stale SHA.
        spec = ws.DEFAULT_SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            import re
            cur_sha12 = ws._svg_sha256(ws.DEFAULT_MOCKUP.read_bytes())[:12]

            rec_bad = Path(tmp) / "review-plan-ok-r1-bad.md"
            rec_bad.write_text(
                "## Plan review: astra\n\nOVERALL: approve\n\n## Round 1: astra\n\nReviewed write.svg.\nOVERALL: needs-attention\n",
                encoding="utf-8",
            )
            rec_comp_only = Path(tmp) / "review-r1-bad-comp-ok.md"
            rec_comp_only.write_text(
                "## Round 1: astra\n\nReviewed write.svg.\nOVERALL: needs-attention\n\n## Completion review: astra\n\nCOMPLETION: complete\n",
                encoding="utf-8",
            )
            rec_ok = Path(tmp) / "review-approve.md"
            rec_ok.write_text(
                f"## Round 1: astra\n\nApproved design/mockups/write.svg ({cur_sha12}).\nOVERALL: approve\n",
                encoding="utf-8",
            )

            approved_row = f"| Write | 2026-12-02 | astra (codex) | approve | `{cur_sha12}` | `docs/reviews/02-interface/write-mockup-signoff.md` |"
            spec_with_app = re.sub(r"(?m)^\| Write \|[^\n]+` \|$", approved_row, spec)
            p_spec = Path(tmp) / "spec-app.md"
            p_spec.write_text(spec_with_app, encoding="utf-8", newline="\n")

            probs_na = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_bad, require_approved=True)
            self.assertTrue(any("cannot sign off" in m for m in probs_na), probs_na)

            # Completion-only verdict after rejected Round 1 must fail.
            probs_comp = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_comp_only, require_approved=True)
            self.assertTrue(any("cannot sign off" in m for m in probs_comp), probs_comp)

            # Wrong/nonexistent record path in row must fail when review_record_path is not overridden.
            wrong_row = approved_row.replace("write-mockup-signoff.md", "does-not-exist.md")
            p_wrong = Path(tmp) / "spec-wrong-rec.md"
            p_wrong.write_text(spec_with_app.replace(approved_row, wrong_row), encoding="utf-8", newline="\n")
            probs_wrong = ws.validate_signoff(spec_path=p_wrong, require_approved=True)
            self.assertTrue(any("not an authorized Write sign-off record" in m for m in probs_wrong), probs_wrong)

            # Unrelated approved record (D02-T02-s21.md) must be rejected immediately as unauthorized.
            unrel_row = approved_row.replace("write-mockup-signoff.md", "D02-T02-s21.md")
            p_unrel = Path(tmp) / "spec-unrel-rec.md"
            p_unrel.write_text(spec_with_app.replace(approved_row, unrel_row), encoding="utf-8", newline="\n")
            probs_unrel = ws.validate_signoff(spec_path=p_unrel, require_approved=True)
            self.assertTrue(any("not an authorized Write sign-off record" in m for m in probs_unrel), probs_unrel)

            # Reconciliation 1 gap 3a: superseded approval mentioning write.svg (without cur_sha12 or with older Candidate) fails.
            rec_superseded = Path(tmp) / "review-superseded-filename.md"
            rec_superseded.write_text(
                "## Round 1: astra\n\nApproved design/mockups/write.svg (111111111111).\nOVERALL: approve\n",
                encoding="utf-8",
            )
            probs_sup = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_superseded, require_approved=True)
            self.assertTrue(any("does not bind digest" in m for m in probs_sup), probs_sup)

            # Reconciliation 1 gap 3a (git Candidate): an approval whose Candidate holds an older write.svg blob fails.
            rec_old_cand = Path(tmp) / "review-old-candidate.md"
            rec_old_cand.write_text(
                "## Round 1: astra\n\n- Candidate: 961df7aecf6a768532202be0b305f556c306b12a\n\nApproved design/mockups/write.svg.\nOVERALL: approve\n",
                encoding="utf-8",
            )
            probs_oldc = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_old_cand, require_approved=True)
            self.assertTrue(any("holds write.svg" in m for m in probs_oldc), probs_oldc)

            # Reconciliation 1 gap 3b: earlier rejected Round 1 mentioning cur_sha12 cannot certify an unrelated Round 2 approval.
            rec_split = Path(tmp) / "review-earlier-round-sha.md"
            rec_split.write_text(
                f"## Round 1: astra\n\nRejected design/mockups/write.svg ({cur_sha12}).\nOVERALL: needs-attention\n\n"
                "## Round 2: astra\n\nApproved unrelated change.\nOVERALL: approve\n",
                encoding="utf-8",
            )
            probs_split = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_split, require_approved=True)
            self.assertTrue(any("does not bind digest" in m for m in probs_split), probs_split)

            # Reconciliation 2 gap 3: an unrelated section's approval on the SAME commit holding cur_sha12 must still fail
            # because its latest Round body never identified the Write mockup or D02 T02 §7.
            rec_unrel_same_commit = Path(tmp) / "review-unrelated-same-commit.md"
            rec_unrel_same_commit.write_text(
                "## Round 1: astra\n\n- Candidate: a18c88e69c330864c78ea61ca6e2f3452346282e\n\n"
                "Reviewed scripts/review-dispatch.py; all gates green.\nOVERALL: approve\n",
                encoding="utf-8",
            )
            probs_unrel_same = ws.validate_signoff(
                spec_path=p_spec, review_record_path=rec_unrel_same_commit, require_approved=True
            )
            self.assertTrue(any("does not identify the Write mockup" in m for m in probs_unrel_same), probs_unrel_same)

            # Valid approved record passes (both LF and Windows CRLF SVG checkouts hash identically).
            probs_ok = ws.validate_signoff(spec_path=p_spec, review_record_path=rec_ok, require_approved=True)
            self.assertEqual(probs_ok, [])
            crlf_svg = Path(tmp) / "write-crlf.svg"
            crlf_svg.write_bytes(ws.DEFAULT_MOCKUP.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            self.assertEqual(ws.validate_signoff(spec_path=p_spec, mockup_path=crlf_svg, review_record_path=rec_ok, require_approved=True), [])
            self.assertEqual(ws.validate_mockup_review(spec_path=ws.DEFAULT_SPEC, mockup_path=crlf_svg), [])

            # Superseded SVG digest fails even with approved record
            stale_row = approved_row.replace(f"`{cur_sha12}`", "`000000000000`")
            p_stale = Path(tmp) / "spec-stale.md"
            p_stale.write_text(spec_with_app.replace(approved_row, stale_row), encoding="utf-8", newline="\n")
            probs_stale = ws.validate_signoff(spec_path=p_stale, review_record_path=rec_ok, require_approved=True)
            self.assertTrue(any("superseded SVG" in m for m in probs_stale), probs_stale)


if __name__ == "__main__":
    unittest.main()
