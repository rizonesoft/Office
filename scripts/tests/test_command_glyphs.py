# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for the Command Glyph Library Decision validator (D02 T02 §2)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "lib"))
import command_glyphs as cg


class CommandGlyphsTests(unittest.TestCase):
    def test_committed_decision_catalog_mapping_and_notice_pass(self):
        self.assertEqual(cg.validate_command_glyphs(), [])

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

    def test_substituting_unavailable_size_or_variant_fails(self):
        catalog = json.loads(cg.DEFAULT_CATALOG.read_bytes().decode("utf-8"))
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        target = next(r for r in data["records"] if r["id"] == "word.home.clipboard.cut")
        # Remove the mapped size from filled in a temporary catalog copy.
        broken_cat = copy.deepcopy(catalog)
        glyph = target["glyph"]
        sz = target["size"]
        broken_cat["icons"][glyph]["filled"] = [s for s in broken_cat["icons"][glyph]["filled"] if s != sz]
        with tempfile.TemporaryDirectory() as tmp:
            cat_p = Path(tmp) / "catalog.json"
            cat_p.write_text(json.dumps(broken_cat), encoding="utf-8")
            problems = cg.validate_command_glyphs(catalog_path=cat_p)
            self.assertTrue(any("lacks size" in msg and "filled" in msg for msg in problems), problems)

    def test_gap_without_original_glyph_id_or_delivery_section_fails(self):
        data = json.loads(cg.DEFAULT_MAPPING.read_bytes().decode("utf-8"))
        gap = next(r for r in data["records"] if r["disposition"] == "gap")
        gap["originalGlyphId"] = ""
        gap["deliverySection"] = "later"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "command-glyphs.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            problems = cg.validate_command_glyphs(mapping_path=p)
            self.assertTrue(any("originalGlyphId" in msg for msg in problems), problems)
            self.assertTrue(any("deliverySection" in msg for msg in problems), problems)

    def test_missing_drawing_rule_or_state_in_doc_fails(self):
        doc_text = cg.DEFAULT_DOC.read_bytes().decode("utf-8")
        broken_doc = doc_text.replace("stroke-linecap", "line-end").replace("| `disabled` |", "| `inactive` |")
        with tempfile.TemporaryDirectory() as tmp:
            doc_p = Path(tmp) / "doc.md"
            doc_p.write_text(broken_doc, encoding="utf-8")
            problems = cg.validate_command_glyphs(doc_path=doc_p)
            self.assertTrue(any("stroke-linecap" in msg for msg in problems), problems)
            self.assertTrue(any("`disabled`" in msg for msg in problems), problems)

    def test_removing_fluent_notice_or_changing_version_fails(self):
        notices = cg.DEFAULT_NOTICES.read_bytes().decode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Removing only the Fluent UI System Icons section must fail even though other MIT notices exist.
            removed = notices.replace("### Fluent UI System Icons", "### Other Icons")
            p1 = Path(tmp) / "notices1.md"
            p1.write_text(removed, encoding="utf-8")
            probs1 = cg.validate_command_glyphs(notices_path=p1)
            self.assertTrue(any("Fluent UI System Icons" in msg for msg in probs1), probs1)
            # 2. Altering the Fluent version must fail.
            wrong_ver = notices.replace("1.1.347", "1.1.999")
            p2 = Path(tmp) / "notices2.md"
            p2.write_text(wrong_ver, encoding="utf-8")
            probs2 = cg.validate_command_glyphs(notices_path=p2)
            self.assertTrue(any("1.1.347" in msg for msg in probs2), probs2)


if __name__ == "__main__":
    unittest.main()
