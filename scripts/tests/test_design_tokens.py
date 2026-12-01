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

    def test_missing_theme_role_is_refused(self):
        tokens, palette, options, spec = load_committed()
        bad = copy.deepcopy(tokens)
        del bad["color"]["theme"]["dark-gray"]["surface"]["ribbon"]
        problems = dt.validate_tokens(bad, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.theme.dark-gray.surface.ribbon" in p for p in problems), problems)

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

    def test_swapped_app_accent_or_failing_contrast_is_refused(self):
        tokens, palette, options, spec = load_committed()
        swapped = copy.deepcopy(tokens)
        swapped["color"]["palette"]["accent"]["write"]["$value"] = palette["apps"]["grid"]["accent"]
        probs = dt.validate_tokens(swapped, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("color.palette.accent.write" in p and "palette.json" in p for p in probs), probs)

        low_contrast = copy.deepcopy(tokens)
        low_contrast["color"]["theme"]["white"]["text"]["secondary"]["$value"] = "#a0a0a0"
        probs_c = dt.validate_tokens(low_contrast, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("theme white" in p and "< 4.5:1" in p for p in probs_c), probs_c)

    def test_unapproved_font_or_exceeded_fit_allowance_is_refused(self):
        tokens, palette, options, spec = load_committed()
        wrong_font = copy.deepcopy(tokens)
        wrong_font["font"]["family"]["ui"]["$value"] = ["Segoe UI", "sans-serif"]
        probs = dt.validate_tokens(wrong_font, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("font.family.ui" in p for p in probs), probs)

        too_wide = copy.deepcopy(tokens)
        too_wide["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["selawik"]["avgLowerAdvancePx"] = 7.0
        probs_w = dt.validate_tokens(too_wide, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("advance width ratio" in p for p in probs_w), probs_w)

    def test_inventory_bound_height_mismatch_and_1px_spacing_are_refused(self):
        tokens, palette, options, spec = load_committed()
        bad_h = copy.deepcopy(tokens)
        bad_h["size"]["ribbonControlLargeHeight"]["$value"] = "80px"
        probs = dt.validate_tokens(bad_h, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("size.ribbonControlLargeHeight" in p and "76px" in p for p in probs), probs)

        bad_sp = copy.deepcopy(tokens)
        bad_sp["spacing"]["0-25"] = {"$type": "dimension", "$value": "1px", "$description": "bad"}
        probs_sp = dt.validate_tokens(bad_sp, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("sub-2px" in p for p in probs_sp), probs_sp)

    def test_high_contrast_refuses_fixed_brand_hex_and_bad_pairing(self):
        tokens, palette, options, spec = load_committed()
        leaked = copy.deepcopy(tokens)
        leaked["color"]["highContrast"]["border"]["focus"]["$value"] = "#366edc"
        probs = dt.validate_tokens(leaked, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("system colour keyword" in p for p in probs), probs)

        # Contrasting light and dark system palettes pass; broken foreground/background pairing fails.
        tmap, _ = dt.collect_tokens(tokens)
        bad_sys = {
            "Canvas": "#000000", "CanvasText": "#111111", "ButtonFace": "#000000", "ButtonText": "#ffffff",
            "ButtonBorder": "#ffffff", "Highlight": "#1aebff", "HighlightText": "#000000",
            "GrayText": "#3ff23f", "LinkText": "#ffff00",
        }
        hc_probs = dt.validate_high_contrast_palette(tmap, bad_sys)
        self.assertTrue(any("text.primary" in p and "below 4.5:1" in p for p in hc_probs), hc_probs)


class ThemePreferenceResolution(unittest.TestCase):
    def test_default_live_os_change_forced_colors_and_reload(self):
        tokens, _, _, _ = load_committed()
        # 1. Default preference is use-system-setting and follows live OS light/dark transitions.
        r_light = dt.resolve_theme_preference(None, os_scheme="light", tokens=tokens)
        self.assertEqual(r_light["savedPreference"], "use-system-setting")
        self.assertEqual(r_light["activeTheme"], "colorful")
        r_dark = dt.resolve_theme_preference(r_light["savedPreference"], os_scheme="dark", tokens=tokens)
        self.assertEqual(r_dark["activeTheme"], "black")

        # 2. Explicit preference (dark-gray) overrides OS scheme, forced colours overrides it without mutating saved,
        #    and ending forced colours restores dark-gray.
        r_hc = dt.resolve_theme_preference("dark-gray", os_scheme="light", forced_colors=True, tokens=tokens)
        self.assertEqual(r_hc["activeTheme"], "high-contrast")
        self.assertEqual(r_hc["savedPreference"], "dark-gray")
        r_restored = dt.resolve_theme_preference(r_hc["savedPreference"], os_scheme="light", forced_colors=False, tokens=tokens)
        self.assertEqual(r_restored["activeTheme"], "dark-gray")

        # 3. Persistence round-trip reloads the saved preference cleanly and refuses unknown values.
        with tempfile.TemporaryDirectory() as tmp:
            pref_file = Path(tmp) / "theme.json"
            for pref in dt.PREFERENCES:
                self.assertEqual(dt.save_and_load_preference(pref, pref_file), pref)
            with self.assertRaises(ValueError):
                dt.save_and_load_preference("sepia", pref_file)


if __name__ == "__main__":
    unittest.main()
