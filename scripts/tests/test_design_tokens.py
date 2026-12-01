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
        self.assertTrue(any("surface.ribbon" in p and "expected system keyword 'Canvas'" in p for p in probs_r), probs_r)

        bad_sys = {
            "Canvas": "#000000", "CanvasText": "#ffffff", "ButtonFace": "#000000", "ButtonText": "#ffffff",
            "ButtonBorder": "#111111", "Highlight": "#1aebff", "HighlightText": "#000000",
            "GrayText": "#3ff23f", "LinkText": "#ffff00",
        }
        probs_bf = dt.validate_high_contrast_palette(tokens, bad_sys)
        self.assertTrue(any("border.default" in p and "surface.subtle" in p and "below 3.0:1" in p for p in probs_bf), probs_bf)

    def test_spec_false_contrast_ratio_is_refused(self):
        tokens, palette, options, spec = load_committed()
        falsified = spec.replace("| `white` | `canvas` | `#ffffff` | `#1a202c` | 16.32:1 |",
                                 "| `white` | `canvas` | `#ffffff` | `#1a202c` | 1.00:1 |", 1)
        probs = dt.validate_tokens(tokens, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=falsified)
        self.assertTrue(any("surface row ('white', 'canvas')" in p for p in probs), probs)

    def test_fixed_theme_substitution_radius_replacement_disabled_hc_and_live_ttf_check(self):
        tokens, palette, options, spec = load_committed()
        # 1. Fixed theme substitution (White -> Black) must fail validation.
        swapped_theme = copy.deepcopy(tokens)
        swapped_theme["$extensions"]["com.rizonesoft.office"]["preferences"]["white"]["theme"] = "black"
        probs_sw = dt.validate_tokens(swapped_theme, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("preferences.white" in p and "expected activeTheme 'white'" in p for p in probs_sw), probs_sw)

        # 2. Replacing the radius scale with a duration token must fail validation.
        bad_radius = copy.deepcopy(tokens)
        bad_radius["radius"] = {"wrong": {"$type": "duration", "$value": {"value": 100, "unit": "ms"}, "$description": "wrong"}}
        probs_rad = dt.validate_tokens(bad_radius, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("radius.md: missing required scale token" in p for p in probs_rad), probs_rad)

        # 3. Changing high-contrast disabled text to Canvas (1:1 on Canvas) must fail validation.
        bad_hc = copy.deepcopy(tokens)
        bad_hc["$extensions"]["com.rizonesoft.office"]["highContrastRoles"]["text"]["disabled"] = "Canvas"
        probs_hc = dt.validate_tokens(bad_hc, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("highContrastRoles.text.disabled" in p and "GrayText" in p for p in probs_hc), probs_hc)

        # 4. Live TrueType measurement of bundled Selawik matches recorded 9 pt metrics (1.00x Segoe UI).
        live_selawik = dt.read_ttf_metrics_at_12px(ROOT / "design" / "fonts" / "selawik" / "selawk.ttf")
        self.assertEqual(live_selawik["unitsPerEm"], 2048)
        self.assertEqual(live_selawik["avgLowerAdvancePx"], 5.92)
        self.assertEqual(live_selawik["lineHeightPx"], 15.96)
        tampered_font = copy.deepcopy(tokens)
        tampered_font["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["selawik"]["avgLowerAdvancePx"] = 5.0
        probs_f = dt.validate_tokens(tampered_font, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("does not match live measurement" in p for p in probs_f), probs_f)

        # 5. Deleting a required spacing token (spacing.1) must fail validation.
        missing_sp = copy.deepcopy(tokens)
        del missing_sp["spacing"]["1"]
        probs_sp = dt.validate_tokens(missing_sp, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("spacing.1: missing required scale token" in p for p in probs_sp), probs_sp)

        # 6. Pointing chosenFontFile at a non-TTF file (e.g. OFL.txt) returns a clean problem instead of struct.error.
        bad_font = copy.deepcopy(tokens)
        bad_font["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["chosenFontFile"] = "design/fonts/selawik/OFL.txt"
        probs_bf = dt.validate_tokens(bad_font, palette_data=palette, options_records=options, inventory_root=ROOT, spec_text=spec)
        self.assertTrue(any("cannot measure" in p and "not a valid TrueType" in p for p in probs_bf), probs_bf)

    def test_font_metrics_reference_null_and_scalar_guards_in_both_modes_and_cli(self):
        # D02 T02 §16: null or truthy scalar values in fontMetricsAt9pt.reference.<key> return named diagnostics
        # in both inventory_root=ROOT and inventory_root=None modes and exit 1 cleanly via check-tokens.py --tokens.
        import subprocess

        tokens, palette, options, spec = load_committed()
        for ref_key in ("segoeUi", "selawik", "plusJakartaSans"):
            for bad_val in (None, "not-an-object", 42):
                mut = copy.deepcopy(tokens)
                mut["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"][ref_key] = bad_val
                for inv_root in (ROOT, None):
                    probs = dt.validate_tokens(
                        mut, palette_data=palette, options_records=options, inventory_root=inv_root, spec_text=spec
                    )
                    expected = f"fontMetricsAt9pt.reference.{ref_key}: must be an object"
                    self.assertIn(expected, probs, (ref_key, bad_val, inv_root, probs))

        # Independent checks must still run when plusJakartaSans is invalid; non-finite/overflow numbers are refused.
        mut_both = copy.deepcopy(tokens)
        mut_both["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["plusJakartaSans"] = None
        mut_both["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["selawik"]["avgLowerAdvancePx"] = 7.0
        for inv_root in (ROOT, None):
            probs_both = dt.validate_tokens(
                mut_both, palette_data=palette, options_records=options, inventory_root=inv_root, spec_text=spec
            )
            self.assertIn("fontMetricsAt9pt.reference.plusJakartaSans: must be an object", probs_both)
            self.assertTrue(any("advance width ratio" in p for p in probs_both), probs_both)

        for field_key, huge_val in (("segoeUi", float("inf")), ("selawik", 10**400), ("plusJakartaSans", float("inf"))):
            mut_huge = copy.deepcopy(tokens)
            mut_huge["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"][field_key]["avgLowerAdvancePx"] = huge_val
            for inv_root in (ROOT, None):
                probs_huge = dt.validate_tokens(
                    mut_huge, palette_data=palette, options_records=options, inventory_root=inv_root, spec_text=spec
                )
                self.assertTrue(
                    any(
                        f"fontMetricsAt9pt.reference.{field_key}.avgLowerAdvancePx: must be a finite number > 0" in p
                        for p in probs_huge
                    ),
                    (field_key, inv_root, probs_huge),
                )

        # CLI refusal path: --tokens with plusJakartaSans=null exits 1 with named diagnostic and no Python traceback.
        mut_cli = copy.deepcopy(tokens)
        mut_cli["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["plusJakartaSans"] = None
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "tokens-bad.json"
            bad_path.write_text(json.dumps(mut_cli), encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "check-tokens.py"), "--tokens", str(bad_path)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=30, creationflags=flags,
            )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("fontMetricsAt9pt.reference.plusJakartaSans: must be an object", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)

    def test_refuses_non_finite_or_non_positive_standalone_font_reference_fields(self):
        # D02 T02 §17: unitsPerEm, capHeightPx, xHeightPx and lineHeightPx must be finite numbers > 0 in both modes.
        import subprocess

        tokens, palette, options, spec = load_committed()
        fields = ("unitsPerEm", "capHeightPx", "xHeightPx", "lineHeightPx")
        bad_values = (
            ("absent", None),
            ("none", None),
            ("bool", True),
            ("string", "8.4"),
            ("zero", 0),
            ("negative", -1.5),
            ("nan", float("nan")),
            ("inf", float("inf")),
            ("overflow", 10**400),
            ("huge-int", 10**5000),
        )
        for ref_key in ("segoeUi", "selawik", "plusJakartaSans"):
            for field in fields:
                for kind, bad_val in bad_values:
                    mut = copy.deepcopy(tokens)
                    entry = mut["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"][ref_key]
                    if kind == "absent":
                        del entry[field]
                    else:
                        entry[field] = bad_val
                    for inv_root in (ROOT, None):
                        probs = dt.validate_tokens(
                            mut, palette_data=palette, options_records=options, inventory_root=inv_root, spec_text=spec
                        )
                        expected_prefix = f"fontMetricsAt9pt.reference.{ref_key}.{field}: must be a finite number > 0"
                        self.assertTrue(
                            any(expected_prefix in p for p in probs),
                            (ref_key, field, kind, inv_root, probs),
                        )

        # Empty dict `{}` is already an object and must report every missing numeric metric field.
        mut_empty = copy.deepcopy(tokens)
        mut_empty["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["segoeUi"] = {}
        for inv_root in (ROOT, None):
            probs_empty = dt.validate_tokens(
                mut_empty, palette_data=palette, options_records=options, inventory_root=inv_root, spec_text=spec
            )
            self.assertNotIn("fontMetricsAt9pt.reference.segoeUi: must be an object", probs_empty)
            for field in ("unitsPerEm", "capHeightPx", "xHeightPx", "avgLowerAdvancePx", "lineHeightPx"):
                self.assertTrue(
                    any(f"fontMetricsAt9pt.reference.segoeUi.{field}: must be a finite number > 0" in p for p in probs_empty),
                    (field, inv_root, probs_empty),
                )

        # Valid standalone data (including a changed finite positive metric) must pass cleanly.
        valid_standalone = copy.deepcopy(tokens)
        valid_standalone["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["selawik"]["capHeightPx"] = 9.0
        self.assertEqual(
            dt.validate_tokens(
                valid_standalone, palette_data=palette, options_records=options, inventory_root=None, spec_text=spec
            ),
            [],
        )

        # CLI refusal path on segoeUi.capHeightPx = 0 (no live-font comparison for Segoe UI).
        mut_cli = copy.deepcopy(tokens)
        mut_cli["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]["reference"]["segoeUi"]["capHeightPx"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "tokens-bad-cap.json"
            bad_path.write_text(json.dumps(mut_cli), encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "check-tokens.py"), "--tokens", str(bad_path)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=30, creationflags=flags,
            )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("fontMetricsAt9pt.reference.segoeUi.capHeightPx: must be a finite number > 0", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)


class ThemePreferenceResolution(unittest.TestCase):
    def test_all_ten_choice_by_os_combinations_forced_colors_and_reload(self):
        tokens, _, _, _ = load_committed()
        expected = [
            ("dark-gray", "light", "dark-gray"),
            ("dark-gray", "dark", "dark-gray"),
            ("black", "light", "black"),
            ("black", "dark", "black"),
            ("white", "light", "white"),
            ("white", "dark", "white"),
            ("colorful", "light", "colorful"),
            ("colorful", "dark", "colorful"),
            ("use-system-setting", "light", "colorful"),
            ("use-system-setting", "dark", "black"),
        ]
        for pref, scheme, want in expected:
            res = dt.resolve_theme_preference(pref, os_scheme=scheme, forced_colors=False, tokens=tokens)
            self.assertEqual(res["activeTheme"], want, (pref, scheme))
            self.assertEqual(res["savedPreference"], pref)
            hc = dt.resolve_theme_preference(pref, os_scheme=scheme, forced_colors=True, tokens=tokens)
            self.assertEqual(hc["activeTheme"], "high-contrast")
            self.assertEqual(hc["savedPreference"], pref)
            restored = dt.resolve_theme_preference(hc["savedPreference"], os_scheme=scheme, forced_colors=False, tokens=tokens)
            self.assertEqual(restored["activeTheme"], want)

        # Default preference when None is use-system-setting.
        r_default = dt.resolve_theme_preference(None, os_scheme="light", tokens=tokens)
        self.assertEqual(r_default["savedPreference"], "use-system-setting")
        self.assertEqual(r_default["activeTheme"], "colorful")

        with tempfile.TemporaryDirectory() as tmp:
            pref_file = Path(tmp) / "theme.json"
            for pref in dt.PREFERENCES:
                self.assertEqual(dt.save_and_load_preference(pref, pref_file), pref)
            with self.assertRaises(ValueError):
                dt.save_and_load_preference("sepia", pref_file)


if __name__ == "__main__":
    unittest.main()
