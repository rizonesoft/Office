# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for design/tokens/tokens.json, scripts/lib/design_tokens.py and scripts/check-tokens.py (D02 T02 §1)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import design_tokens as dt


def load_committed():
    return (
        json.loads(dt.TOKENS_PATH.read_text(encoding="utf-8")),
        json.loads(dt.PALETTE_PATH.read_text(encoding="utf-8")),
        json.loads(dt.OPTIONS_PATH.read_text(encoding="utf-8")),
        dt.SPEC_PATH.read_text(encoding="utf-8"),
    )


class DesignTokensValidation(unittest.TestCase):
    def test_committed_tokens_and_spec_pass(self):
        tokens, palette, options, spec = load_committed()
        problems = dt.validate_tokens(
            tokens, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec
        )
        self.assertEqual(problems, [])

    def test_empty_root_or_empty_group_is_refused(self):
        self.assertTrue(dt.validate_tokens({}))
        tokens, palette, options, spec = load_committed()
        bad = copy.deepcopy(tokens)
        bad["radius"] = {}
        problems = dt.validate_tokens(bad, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("radius" in p and "empty" in p for p in problems), problems)

    def test_missing_theme_role_and_invalid_preference_target_are_refused(self):
        tokens, palette, options, spec = load_committed()
        bad = copy.deepcopy(tokens)
        del bad["color"]["theme"]["dark-gray"]["surface"]["ribbon"]
        problems = dt.validate_tokens(bad, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.theme.dark-gray.surface.ribbon" in p for p in problems), problems)

        bad_pref = copy.deepcopy(tokens)
        bad_pref["$extensions"]["com.rizonesoft.office"]["preferences"]["use-system-setting"]["lightTheme"] = "sepia"
        probs_p = dt.validate_tokens(bad_pref, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("sepia" in p for p in probs_p), probs_p)

    def test_broken_and_cyclic_aliases_are_refused(self):
        tokens, palette, options, spec = load_committed()
        broken = copy.deepcopy(tokens)
        broken["color"]["theme"]["white"]["surface"]["ribbon"]["$value"] = "{color.palette.neutral.doesNotExist}"
        probs = dt.validate_tokens(broken, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("unknown token reference" in p for p in probs), probs)

        cyclic = copy.deepcopy(tokens)
        cyclic["spacing"]["1"]["$value"] = "{spacing.2}"
        cyclic["spacing"]["2"]["$value"] = "{spacing.1}"
        probs_cyc = dt.validate_tokens(cyclic, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("cyclic token reference" in p for p in probs_cyc), probs_cyc)

    def test_swapped_uppercase_missing_accent_and_translucent_text_are_refused(self):
        tokens, palette, options, spec = load_committed()
        swapped = copy.deepcopy(tokens)
        swapped["color"]["palette"]["accent"]["write"]["$value"] = copy.deepcopy(tokens["color"]["palette"]["accent"]["grid"]["$value"])
        probs = dt.validate_tokens(swapped, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.palette.accent.write" in p and "palette.json" in p for p in probs), probs)

        upper = copy.deepcopy(tokens)
        upper["color"]["palette"]["accent"]["write"]["$value"]["hex"] = "#366EDC"
        probs_u = dt.validate_tokens(upper, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.palette.accent.write" in p and "palette.json" in p for p in probs_u), probs_u)

        missing_acc = copy.deepcopy(tokens)
        del missing_acc["color"]["palette"]["accent"]["write"]
        probs_m = dt.validate_tokens(missing_acc, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.palette.accent.write: missing" in p for p in probs_m), probs_m)

        translucent = copy.deepcopy(tokens)
        translucent["color"]["palette"]["neutral"]["925"]["$value"]["alpha"] = 0.0
        probs_t = dt.validate_tokens(translucent, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("opaque color required" in p for p in probs_t), probs_t)

    def test_unapproved_font_oversized_body_and_bad_typography_field_type_are_refused(self):
        tokens, palette, options, spec = load_committed()
        wrong_font = copy.deepcopy(tokens)
        wrong_font["font"]["family"]["ui"]["$value"] = ["Segoe UI", "sans-serif"]
        probs = dt.validate_tokens(wrong_font, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("font.family.ui" in p for p in probs), probs)

        huge_body = copy.deepcopy(tokens)
        huge_body["font"]["size"]["body"]["$value"] = {"value": 40, "unit": "px"}
        probs_h = dt.validate_tokens(huge_body, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("typography.body: resolved line box" in p for p in probs_h), probs_h)

        bad_typo = copy.deepcopy(tokens)
        bad_typo["typography"]["body"]["$value"]["fontSize"] = {"value": 100, "unit": "ms"}
        probs_bt = dt.validate_tokens(bad_typo, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("typography.body.fontSize" in p for p in probs_bt), probs_bt)

    def test_inventory_binding_missing_path_escape_height_mismatch_and_1px_spacing_are_refused(self):
        tokens, palette, options, spec = load_committed()
        dropped = copy.deepcopy(tokens)
        del dropped["$extensions"]["com.rizonesoft.office"]["inventorySizeBindings"]["size.statusbarHeight"]
        dropped["size"]["statusbarHeight"]["$value"] = {"value": 400, "unit": "px"}
        probs_d = dt.validate_tokens(dropped, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("missing required binding for size.statusbarHeight" in p for p in probs_d), probs_d)

        escaped = copy.deepcopy(tokens)
        escaped["$extensions"]["com.rizonesoft.office"]["inventorySizeBindings"]["size.statusbarHeight"]["file"] = r"\\server\share\x.json"
        probs_e = dt.validate_tokens(escaped, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("absolute or UNC path" in p for p in probs_e), probs_e)

        missing_f = copy.deepcopy(tokens)
        missing_f["$extensions"]["com.rizonesoft.office"]["inventorySizeBindings"]["size.statusbarHeight"]["file"] = "design/inventory/does-not-exist.json"
        probs_mf = dt.validate_tokens(missing_f, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("cannot read" in p for p in probs_mf), probs_mf)

        bad_sp = copy.deepcopy(tokens)
        bad_sp["spacing"]["0-25"] = {"$type": "dimension", "$value": {"value": 1, "unit": "px"}, "$description": "bad"}
        probs_sp = dt.validate_tokens(bad_sp, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("sub-2px" in p for p in probs_sp), probs_sp)

    def test_high_contrast_refuses_fixed_brand_hex_and_bad_ribbon_pairing(self):
        tokens, palette, options, spec = load_committed()
        leaked = copy.deepcopy(tokens)
        leaked["$extensions"]["com.rizonesoft.office"]["highContrastRoles"]["border"]["focus"] = "#366edc"
        probs = dt.validate_tokens(leaked, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("system colour keyword" in p for p in probs), probs)

        bad_ribbon = copy.deepcopy(tokens)
        bad_ribbon["$extensions"]["com.rizonesoft.office"]["highContrastRoles"]["surface"]["ribbon"] = "CanvasText"
        probs_r = dt.validate_tokens(bad_ribbon, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("surface.ribbon" in p and "below 4.5:1" in p for p in probs_r), probs_r)

    def test_spec_false_contrast_ratio_is_refused(self):
        tokens, palette, options, spec = load_committed()
        falsified = spec.replace("| `white` | `canvas` | `#ffffff` | `#1a202c` | 16.32:1 |",
                                 "| `white` | `canvas` | `#ffffff` | `#1a202c` | 1.00:1 |", 1)
        probs = dt.validate_tokens(tokens, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=falsified)
        self.assertTrue(any("surface row ('white', 'canvas')" in p for p in probs), probs)


class ThemePreferenceResolution(unittest.TestCase):
    def test_default_live_os_change_forced_colors_and_reload(self):
        tokens, _, _, _ = load_committed()
        r_light = dt.resolve_theme_preference(None, os_scheme="light", tokens=tokens)
        self.assertEqual(r_light["savedPreference"], "use-system-setting")
        self.assertEqual(r_light["activeTheme"], "colorful")
        r_dark = dt.resolve_theme_preference(r_light["savedPreference"], os_scheme="dark", tokens=tokens)
        self.assertEqual(r_dark["activeTheme"], "black")

        r_hc = dt.resolve_theme_preference("dark-gray", os_scheme="light", forced_colors=True, tokens=tokens)
        self.assertEqual(r_hc["activeTheme"], "high-contrast")
        self.assertEqual(r_hc["savedPreference"], "dark-gray")
        r_restored = dt.resolve_theme_preference(r_hc["savedPreference"], os_scheme="light", forced_colors=False, tokens=tokens)
        self.assertEqual(r_restored["activeTheme"], "dark-gray")

        with tempfile.TemporaryDirectory() as tmp:
            pref_file = Path(tmp) / "theme.json"
            for pref in dt.PREFERENCES:
                self.assertEqual(dt.save_and_load_preference(pref, pref_file), pref)
            with self.assertRaises(ValueError):
                dt.save_and_load_preference("sepia", pref_file)


if __name__ == "__main__":
    unittest.main()
