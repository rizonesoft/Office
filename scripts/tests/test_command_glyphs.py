# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Command Glyph Library Decision validator (D02 T02 §2)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "lib"))
import command_glyphs as cg


class CommandGlyphsTests(unittest.TestCase):
    def test_committed_decision_catalog_mapping_and_notice_pass(self):
        self.assertEqual(cg.validate_command_glyphs(), [])
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        by_id = {r["id"]: r for r in data["records"]}
        # Opposite controls must not share the same zoom glyph (round 1 finding 2).
        self.assertEqual(by_id["shell.statusbar.zoomOut"]["glyph"], "ic_fluent_zoom_out")
        self.assertEqual(by_id["shell.statusbar.zoomIn"]["glyph"], "ic_fluent_zoom_in")
        # Screenshot must map to Fluent ic_fluent_screenshot rather than a false gap (round 1 finding 3).
        screenshot_recs = [r for r in data["records"] if r.get("label") == "Screenshot" and r["kind"] == "control"]
        self.assertTrue(screenshot_recs)
        for rec in screenshot_recs:
            self.assertEqual(rec["disposition"], "fluent")
            self.assertEqual(rec["glyph"], "ic_fluent_screenshot")

    def test_dropping_paste_keep_text_only_fails(self):
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        before = len(data["records"])
        data["records"] = [r for r in data["records"] if r["id"] != "word.home.clipboard.paste.keep-text-only"]
        self.assertEqual(len(data["records"]), before - 1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "command-glyphs.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            problems = cg.validate_command_glyphs(mapping_path=p)
            self.assertTrue(any("word.home.clipboard.paste.keep-text-only" in msg for msg in problems), problems)

    def test_unhashable_size_reports_diagnostic_instead_of_typeerror(self):
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        next(r for r in data["records"] if r["id"] == "word.home.clipboard.cut")["size"] = []
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "command-glyphs.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            problems = cg.validate_command_glyphs(mapping_path=p)
            self.assertTrue(any("word.home.clipboard.cut" in msg and "size" in msg for msg in problems), problems)

    def test_substituting_unavailable_size_or_variant_fails(self):
        catalog = json.loads(cg.DEFAULT_CATALOG.read_bytes().decode("utf-8"))
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        target = next(r for r in data["records"] if r["id"] == "word.home.clipboard.cut")
        broken_cat = copy.deepcopy(catalog)
        glyph = target["glyph"]
        sz = target["size"]
        broken_cat["icons"][glyph]["filled"] = [s for s in broken_cat["icons"][glyph]["filled"] if s != sz]
        with tempfile.TemporaryDirectory() as tmp:
            cat_p = Path(tmp) / "catalog.json"
            cat_p.write_text(json.dumps(broken_cat), encoding="utf-8")
            problems = cg.validate_command_glyphs(catalog_path=cat_p)
            self.assertTrue(any("lacks size" in msg and "filled" in msg for msg in problems), problems)

    def test_gap_without_valid_original_glyph_id_or_real_delivery_section_fails(self):
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        gap = next(r for r in data["records"] if r["disposition"] == "gap")
        gap["originalGlyphId"] = ""
        gap["deliverySection"] = "D99 T99 §999"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "command-glyphs.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            problems = cg.validate_command_glyphs(mapping_path=p)
            self.assertTrue(any("originalGlyphId" in msg for msg in problems), problems)
            self.assertTrue(any("D99 T99 §999" in msg for msg in problems), problems)

    def test_state_row_mismatch_unknown_token_and_missing_drawing_rule_fail(self):
        doc_text = cg.DEFAULT_DOC.read_text(encoding="utf-8")
        broken_doc = (
            doc_text
            .replace("stroke-linecap", "line-end")
            .replace(
                "| `disabled` | `regular` | `color.theme.<theme>.text.disabled` | `GrayText` |",
                "| `disabled` | `regular` | `color.theme.<theme>.text.nonexistent` | `HighlightText` |",
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            doc_p = Path(tmp) / "doc.md"
            doc_p.write_text(broken_doc, encoding="utf-8", newline="\n")
            problems = cg.validate_command_glyphs(doc_path=doc_p)
            self.assertTrue(any("stroke-linecap" in msg for msg in problems), problems)
            self.assertTrue(any("`disabled`" in msg and "`GrayText`" in msg for msg in problems), problems)
            self.assertTrue(any("text.nonexistent" in msg for msg in problems), problems)
            # Also prove CRLF checkout files produce the exact same diagnostics as LF (round 1 finding 5).
            doc_crlf = Path(tmp) / "doc-crlf.md"
            doc_crlf.write_bytes(broken_doc.replace("\n", "\r\n").encode("utf-8"))
            problems_crlf = cg.validate_command_glyphs(doc_path=doc_crlf)
            self.assertEqual([msg.replace(str(doc_crlf), str(doc_p)) for msg in problems_crlf], problems)

    def test_removing_fluent_notice_truncating_mit_or_altering_commit_fails(self):
        notices = cg.DEFAULT_NOTICES.read_text(encoding="utf-8")
        catalog = json.loads(cg.DEFAULT_CATALOG.read_bytes().decode("utf-8"))
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Removing only the Fluent UI System Icons section must fail.
            removed = notices.replace("### Fluent UI System Icons", "### Other Icons")
            p1 = Path(tmp) / "notices1.md"
            p1.write_text(removed, encoding="utf-8", newline="\n")
            probs1 = cg.validate_command_glyphs(notices_path=p1)
            self.assertTrue(any("Fluent UI System Icons" in msg for msg in probs1), probs1)
            # 2. Removing the redistribution paragraph from the MIT notice must fail (round 1 finding 6).
            truncated = notices.replace(
                "The above copyright notice and this permission notice shall be included in all\n"
                "copies or substantial portions of the Software.\n\n",
                "",
            )
            p2 = Path(tmp) / "notices2.md"
            p2.write_text(truncated, encoding="utf-8", newline="\n")
            probs2 = cg.validate_command_glyphs(notices_path=p2)
            self.assertTrue(any("full verbatim MIT licence text" in msg for msg in probs2), probs2)
            # 3. Replacing commit with a short prefix in both catalog and mapping must fail (round 1 finding 7).
            bad_cat = copy.deepcopy(catalog)
            bad_map = copy.deepcopy(data)
            bad_cat["commit"] = "a3"
            bad_map["commit"] = "a3"
            cat_p = Path(tmp) / "cat.json"
            map_p = Path(tmp) / "map.json"
            cat_p.write_text(json.dumps(bad_cat), encoding="utf-8", newline="\n")
            map_p.write_text(json.dumps(bad_map), encoding="utf-8", newline="\n")
            probs3 = cg.validate_command_glyphs(mapping_path=map_p, catalog_path=cat_p)
            self.assertTrue(any(cg.EXPECTED_COMMIT in msg for msg in probs3), probs3)

    def test_mutating_only_fluent_notice_version_field_fails(self):
        # D02 T02 §19: changing only `- Version: 1.1.347` to `- Version: 1.1.999` while keeping
        # `fluent-catalog-1.1.347.json` intact on the `- What:` line must fail naming the Version mismatch.
        notices = cg.DEFAULT_NOTICES.read_text(encoding="utf-8")
        mutated = notices.replace("- Version: 1.1.347 ", "- Version: 1.1.999 ", 1)
        self.assertNotEqual(mutated, notices)
        self.assertIn("fluent-catalog-1.1.347.json", mutated)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "notices-ver.md"
            p.write_text(mutated, encoding="utf-8", newline="\n")
            probs = cg.validate_command_glyphs(notices_path=p)
            self.assertTrue(any("- Version:" in msg and "1.1.347" in msg for msg in probs), probs)
            # Round 1 finding 1: 41-char commit containing the expected hash must fail.
            bad_commit = notices.replace(cg.EXPECTED_COMMIT, cg.EXPECTED_COMMIT + "0", 1)
            p_commit = Path(tmp) / "notices-commit.md"
            p_commit.write_text(bad_commit, encoding="utf-8", newline="\n")
            probs_commit = cg.validate_command_glyphs(notices_path=p_commit)
            self.assertTrue(any("declares commit" in msg and cg.EXPECTED_COMMIT in msg for msg in probs_commit),
                            probs_commit)
            # Round 1 finding 2: empty '- Version:' line with payload on the next line must fail.
            split_ver = notices.replace("- Version: 1.1.347 ", "- Version:\n1.1.347 ", 1)
            p_split = Path(tmp) / "notices-split.md"
            p_split.write_text(split_ver, encoding="utf-8", newline="\n")
            probs_split = cg.validate_command_glyphs(notices_path=p_split)
            self.assertTrue(any("- Version:" in msg for msg in probs_split), probs_split)
            # Round 1 finding 3: duplicate conflicting '- Version:' lines must fail.
            dup_ver = notices.replace("- Version: 1.1.347 ", "- Version: 1.1.999\n- Version: 1.1.347 ", 1)
            p_dup = Path(tmp) / "notices-dup.md"
            p_dup.write_text(dup_ver, encoding="utf-8", newline="\n")
            probs_dup = cg.validate_command_glyphs(notices_path=p_dup)
            self.assertTrue(any("exactly one '- Version:' line" in msg for msg in probs_dup), probs_dup)
            # Round 1 finding 4: prefix-matching heading '### Fluent UI System Icons Archive' must fail.
            bad_head = notices.replace("### Fluent UI System Icons", "### Fluent UI System Icons Archive", 1)
            p_head = Path(tmp) / "notices-head.md"
            p_head.write_text(bad_head, encoding="utf-8", newline="\n")
            probs_head = cg.validate_command_glyphs(notices_path=p_head)
            self.assertTrue(any("missing '### Fluent UI System Icons'" in msg for msg in probs_head), probs_head)

    def test_multiple_commit_declarations_on_version_line_fail(self):
        # D02 T02 §20: a '- Version:' line declaring more than one commit (conflicting hex, malformed
        # non-hex token, or repeated exact pin) must fail in both the validator and the CLI.
        notices = cg.DEFAULT_NOTICES.read_text(encoding="utf-8")
        anchor = f"commit `{cg.EXPECTED_COMMIT}`"
        self.assertIn(anchor, notices)
        cases = (
            ("conflicting-hex", f"{anchor}, commit `deadbeef`"),
            ("malformed-token", f"{anchor}, COMMIT `unknown`"),
            ("repeated-pin", f"{anchor}, commit `{cg.EXPECTED_COMMIT}`"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for name, replacement in cases:
                mutated = notices.replace(anchor, replacement, 1)
                self.assertNotEqual(mutated, notices)
                p = Path(tmp) / f"notices-{name}.md"
                p.write_text(mutated, encoding="utf-8", newline="\n")
                probs = cg.validate_command_glyphs(notices_path=p)
                self.assertTrue(
                    any("- Version:" in msg and "exactly one commit" in msg for msg in probs),
                    (name, probs),
                )
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "check-command-glyphs.py"), "--notices", str(p)],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(proc.returncode, 1, (name, proc.stdout, proc.stderr))
                self.assertIn("- Version:", proc.stderr)
                self.assertIn("exactly one commit", proc.stderr)
            # Round 1 finding 1: unreadable --notices path (e.g. directory) returns exit 1 with concise stderr.
            dir_proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "check-command-glyphs.py"), "--notices", tmp],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(dir_proc.returncode, 1, (dir_proc.stdout, dir_proc.stderr))
            self.assertNotIn("Traceback", dir_proc.stderr)
            self.assertIn("unable to read input", dir_proc.stderr)


if __name__ == "__main__":
    unittest.main()
