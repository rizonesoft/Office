# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Design token validation, alias resolution, theme preference resolution and WCAG contrast checks (D02 T02 §1)."""
from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
TOKENS_PATH = ROOT / "design" / "tokens" / "tokens.json"
PALETTE_PATH = ROOT / "assets" / "icons" / "palette.json"
OPTIONS_PATH = ROOT / "design" / "inventory" / "word" / "options.json"
SPEC_PATH = ROOT / "design" / "SPEC.md"

RENDERED_THEMES = ("white", "colorful", "dark-gray", "black")
PREFERENCES = ("dark-gray", "black", "white", "use-system-setting", "colorful")
REQUIRED_SURFACES = ("canvas", "base", "ribbon", "titlebar", "elevated", "subtle")
REQUIRED_TEXT = ("primary", "secondary", "disabled", "onAccent", "onSelection", "link")
REQUIRED_BORDERS = ("subtle", "default", "strong", "focus")
REQUIRED_APPS = ("write", "grid", "stage", "flow", "plan", "mail")
REQUIRED_GROUPS = ("color", "font", "typography", "spacing", "size", "radius", "elevation", "motion")
VALID_DTCG_TYPES = frozenset({
    "color", "dimension", "fontFamily", "fontWeight", "duration", "cubicBezier", "number", "shadow", "typography",
    "string",
})
SYSTEM_COLOR_KEYWORDS = frozenset({
    "Canvas", "CanvasText", "ButtonFace", "ButtonText", "ButtonBorder",
    "Highlight", "HighlightText", "GrayText", "LinkText",
})
ALIAS_RE = re.compile(r"^\{([A-Za-z0-9_.-]+)\}$")
HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
DIMENSION_RE = re.compile(r"^-?\d+(?:\.\d+)?px$")
DURATION_RE = re.compile(r"^\d+(?:\.\d+)?ms$")
THEME_SETTING_ID = "word.options.general.personalize-your-copy-of-microsoft-office.office-theme"


def relative_luminance(hex_color: str) -> float:
    """WCAG 2.2 relative luminance for a #rrggbb colour."""
    raw = hex_color.lstrip("#")
    if len(raw) == 8:
        raw = raw[:6]
    channels = []
    for i in (0, 2, 4):
        c = int(raw[i:i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 2.2 contrast ratio between two #rrggbb colours."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def collect_tokens(data: dict) -> tuple[dict[str, dict], list[str]]:
    """Collect every leaf DTCG token (dot-joined path -> token dict) and report empty groups iteratively."""
    tokens: dict[str, dict] = {}
    problems: list[str] = []
    stack: list[tuple[str, dict]] = [("", data)]
    while stack:
        prefix, node = stack.pop()
        if not isinstance(node, dict):
            problems.append(f"{prefix or '<root>'}: group must be an object")
            continue
        if "$value" in node:
            tokens[prefix] = node
            continue
        children = [(k, v) for k, v in node.items() if not k.startswith("$")]
        if not children:
            problems.append(f"{prefix or '<root>'}: empty token group")
            continue
        for key, value in reversed(children):
            child_path = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                stack.append((child_path, value))
            else:
                problems.append(f"{child_path}: non-object entry outside a token leaf")
    return tokens, problems


def resolve_token_value(path: str, tokens: dict[str, dict], visiting: set[str] | None = None):
    """Resolve DTCG alias references ({a.b.c}) recursively inside composite objects with cycle detection."""
    if path not in tokens:
        raise KeyError(f"unknown token reference: {path}")
    seen = set() if visiting is None else set(visiting)
    if path in seen:
        raise ValueError(f"cyclic token reference involving {path}")
    seen.add(path)
    val = tokens[path]["$value"]

    def _resolve_raw(raw):
        if isinstance(raw, str):
            m = ALIAS_RE.match(raw)
            if m:
                return resolve_token_value(m.group(1), tokens, seen)
            return raw
        if isinstance(raw, dict):
            return {k: _resolve_raw(v) for k, v in raw.items()}
        if isinstance(raw, list):
            return [_resolve_raw(v) for v in raw]
        return raw

    return _resolve_raw(val)


def parse_px(value: str) -> float:
    """Return numeric pixel size from a dimension string like '24px'."""
    if not isinstance(value, str) or not DIMENSION_RE.match(value):
        raise ValueError(f"expected pixel dimension, got {value!r}")
    return float(value[:-2])


def resolve_theme_preference(
    preference: str | None,
    *,
    os_scheme: str = "light",
    forced_colors: bool = False,
    tokens: dict | None = None,
) -> dict:
    """Resolve a saved office-theme preference into the active rendered theme without mutating the saved preference.

    - Default preference when None or omitted is 'use-system-setting'.
    - Forced colours (Windows high contrast) always overrides any explicit or system preference, while preserving
      savedPreference so ending forced colours restores the user's chosen theme.
    - 'use-system-setting' resolves dynamically to 'colorful' (light OS) or 'black' (dark OS).
    """
    if os_scheme not in ("light", "dark"):
        raise ValueError(f"unknown os_scheme {os_scheme!r}; expected 'light' or 'dark'")
    ext = (tokens or {}).get("$extensions", {}).get("com.rizonesoft.office", {})
    default_pref = ext.get("defaultPreference", "use-system-setting")
    pref = default_pref if preference is None else preference
    if pref not in PREFERENCES:
        raise ValueError(f"unknown theme preference {pref!r}; expected one of {PREFERENCES}")
    if forced_colors:
        return {
            "savedPreference": pref,
            "activeTheme": "high-contrast",
            "forcedColors": True,
            "osScheme": os_scheme,
        }
    if pref == "use-system-setting":
        prefs_meta = ext.get("preferences", {}).get("use-system-setting", {})
        light_theme = prefs_meta.get("lightTheme", "colorful")
        dark_theme = prefs_meta.get("darkTheme", "black")
        active = light_theme if os_scheme == "light" else dark_theme
    else:
        active = pref
    return {
        "savedPreference": pref,
        "activeTheme": active,
        "forcedColors": False,
        "osScheme": os_scheme,
    }


def save_and_load_preference(preference: str, path: Path) -> str:
    """Persist a theme preference to JSON and read it back, refusing unknown values."""
    if preference not in PREFERENCES:
        raise ValueError(f"cannot save unknown theme preference {preference!r}")
    payload = {"officeTheme": preference}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    val = loaded.get("officeTheme")
    if val not in PREFERENCES:
        raise ValueError(f"corrupt persisted theme preference {val!r}")
    return val


def resolve_high_contrast(tokens_map: dict[str, dict], system_palette: dict[str, str]) -> dict[str, str]:
    """Resolve color.highContrast.* system-colour keywords against a concrete Windows system palette."""
    resolved: dict[str, str] = {}
    for path, leaf in sorted(tokens_map.items()):
        if not path.startswith("color.highContrast."):
            continue
        role = path[len("color.highContrast."):]
        kw = resolve_token_value(path, tokens_map)
        if not isinstance(kw, str) or kw not in SYSTEM_COLOR_KEYWORDS:
            raise ValueError(f"{path}: {kw!r} is not an allowed CSS Color 4 system colour keyword")
        if kw not in system_palette:
            raise KeyError(f"{path}: system palette missing keyword {kw!r}")
        resolved[role] = system_palette[kw]
    return resolved


def validate_high_contrast_palette(tokens_map: dict[str, dict], system_palette: dict[str, str]) -> list[str]:
    """Validate that high-contrast roles use only system keywords and preserve contrast on the given system palette."""
    problems: list[str] = []
    try:
        resolved = resolve_high_contrast(tokens_map, system_palette)
    except (ValueError, KeyError) as exc:
        return [str(exc)]
    required_roles = (
        "surface.canvas", "surface.base", "surface.ribbon", "surface.titlebar", "surface.elevated",
        "surface.subtle", "surface.selection", "text.primary", "text.secondary", "text.disabled",
        "text.onAccent", "text.onSelection", "text.onButton", "text.link",
        "border.subtle", "border.default", "border.strong", "border.focus",
        "icon.default", "icon.onCanvas", "icon.onSelection",
    )
    for role in required_roles:
        if role not in resolved:
            problems.append(f"color.highContrast.{role}: missing required high-contrast role")
    if problems:
        return problems
    # Text / foreground pairs must reach at least 4.5:1; borders and focus ring at least 3.0:1.
    text_pairs = (
        ("text.primary", "surface.canvas", 4.5),
        ("text.secondary", "surface.canvas", 4.5),
        ("text.onSelection", "surface.selection", 4.5),
        ("text.onAccent", "surface.selection", 4.5),
        ("text.onButton", "surface.subtle", 4.5),
        ("text.link", "surface.canvas", 4.5),
        ("icon.default", "surface.subtle", 3.0),
        ("icon.onCanvas", "surface.canvas", 3.0),
        ("icon.onSelection", "surface.selection", 3.0),
        ("border.default", "surface.canvas", 3.0),
        ("border.focus", "surface.canvas", 3.0),
    )
    for fg_role, bg_role, minimum in text_pairs:
        ratio = contrast_ratio(resolved[fg_role], resolved[bg_role])
        if ratio < minimum:
            problems.append(
                f"highContrast {fg_role} ({resolved[fg_role]}) on {bg_role} ({resolved[bg_role]}): "
                f"contrast {ratio:.2f}:1 is below {minimum:.1f}:1"
            )
    return problems


def _validate_token_types(tokens: dict[str, dict]) -> list[str]:
    problems: list[str] = []
    for path, leaf in sorted(tokens.items()):
        ttype = leaf.get("$type")
        if ttype not in VALID_DTCG_TYPES:
            problems.append(f"{path}: missing or invalid $type {ttype!r}")
            continue
        try:
            val = resolve_token_value(path, tokens)
        except (KeyError, ValueError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        if ttype == "color":
            if not isinstance(val, str) or not HEX_COLOR_RE.match(val):
                problems.append(f"{path}: color value {val!r} must be #rrggbb or #rrggbbaa")
        elif ttype == "dimension":
            if not isinstance(val, str) or not DIMENSION_RE.match(val):
                problems.append(f"{path}: dimension value {val!r} must use px units")
        elif ttype == "duration":
            if not isinstance(val, str) or not DURATION_RE.match(val):
                problems.append(f"{path}: duration value {val!r} must use ms units")
        elif ttype == "fontFamily":
            if not isinstance(val, list) or not val or not all(isinstance(x, str) and x for x in val):
                problems.append(f"{path}: fontFamily must be a non-empty list of strings")
        elif ttype == "fontWeight":
            if not isinstance(val, int) or not (100 <= val <= 900):
                problems.append(f"{path}: fontWeight {val!r} must be an integer 100..900")
        elif ttype == "number":
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                problems.append(f"{path}: number value {val!r} must be numeric")
        elif ttype == "cubicBezier":
            if (not isinstance(val, list) or len(val) != 4
                    or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in val)):
                problems.append(f"{path}: cubicBezier must be a 4-number list")
        elif ttype == "shadow":
            req = ("color", "offsetX", "offsetY", "blur", "spread")
            if not isinstance(val, dict) or any(k not in val for k in req):
                problems.append(f"{path}: shadow must define {req}")
            else:
                if not isinstance(val["color"], str) or not HEX_COLOR_RE.match(val["color"]):
                    problems.append(f"{path}: shadow color {val['color']!r} must be hex")
                for dim_k in ("offsetX", "offsetY", "blur", "spread"):
                    if not isinstance(val[dim_k], str) or not DIMENSION_RE.match(val[dim_k]):
                        problems.append(f"{path}: shadow {dim_k} {val[dim_k]!r} must use px")
        elif ttype == "typography":
            req = ("fontFamily", "fontSize", "fontWeight", "lineHeight")
            if not isinstance(val, dict) or any(k not in val for k in req):
                problems.append(f"{path}: typography must define {req}")
        elif ttype == "string":
            if path.startswith("color.highContrast."):
                if not isinstance(val, str) or val not in SYSTEM_COLOR_KEYWORDS:
                    problems.append(f"{path}: high-contrast token {val!r} must be a CSS Color 4 system colour keyword")
            elif not isinstance(val, str) or not val:
                problems.append(f"{path}: string token must be non-empty")
    return problems


def validate_tokens(
    data: dict,
    *,
    palette_data: dict | None = None,
    options_records: list | None = None,
    inventory_root: Path | None = None,
    spec_text: str | None = None,
) -> list[str]:
    """Validate design/tokens/tokens.json against D02 T02 §1 rules."""
    problems: list[str] = []
    if not isinstance(data, dict) or not data:
        return ["tokens.json: root must be a non-empty JSON object"]
    for group in REQUIRED_GROUPS:
        if group not in data or not isinstance(data[group], dict) or not data[group]:
            problems.append(f"{group}: missing or empty required top-level token group")
    tokens, collect_problems = collect_tokens(data)
    problems.extend(collect_problems)
    problems.extend(_validate_token_types(tokens))
    if problems:
        return problems

    # 1. Verify all 5 captured office-theme choices in word/options.json are mapped.
    ext = data.get("$extensions", {}).get("com.rizonesoft.office", {})
    prefs = ext.get("preferences", {})
    for pref in PREFERENCES:
        if pref not in prefs:
            problems.append(f"$extensions.preferences.{pref}: missing mapping for captured office-theme choice")
    if options_records is not None:
        child_ids = {
            r["id"] for r in options_records
            if isinstance(r, dict) and r.get("parent") == THEME_SETTING_ID and isinstance(r.get("id"), str)
        }
        mapped_ids = {v.get("inventoryId") for v in prefs.values() if isinstance(v, dict)}
        for missing_id in sorted(child_ids - mapped_ids):
            problems.append(f"office-theme choice {missing_id} is not mapped in tokens.json $extensions.preferences")

    # 2. Verify all 4 rendered themes define required surfaces/text/borders and pass WCAG 4.5:1 body text.
    for theme in RENDERED_THEMES:
        for role in REQUIRED_SURFACES:
            p = f"color.theme.{theme}.surface.{role}"
            if p not in tokens:
                problems.append(f"{p}: missing required surface token")
        for role in REQUIRED_TEXT:
            p = f"color.theme.{theme}.text.{role}"
            if p not in tokens:
                problems.append(f"{p}: missing required text token")
        for role in REQUIRED_BORDERS:
            p = f"color.theme.{theme}.border.{role}"
            if p not in tokens:
                problems.append(f"{p}: missing required border token")
        if any(f"color.theme.{theme}." in pr for pr in problems):
            continue
        primary_fg = resolve_token_value(f"color.theme.{theme}.text.primary", tokens)
        secondary_fg = resolve_token_value(f"color.theme.{theme}.text.secondary", tokens)
        for srole in REQUIRED_SURFACES:
            bg = resolve_token_value(f"color.theme.{theme}.surface.{srole}", tokens)
            for label, fg in (("text.primary", primary_fg), ("text.secondary", secondary_fg)):
                ratio = contrast_ratio(fg, bg)
                if ratio < 4.5:
                    problems.append(
                        f"theme {theme}: {label} ({fg}) on surface.{srole} ({bg}) is {ratio:.2f}:1 (< 4.5:1)"
                    )

    # 3. Verify all 6 app accents match assets/icons/palette.json and reach >= 3.0:1 on every title bar surface;
    #    and verify colorful app-tinted titlebar text reaches >= 4.5:1.
    pal_apps = (palette_data or {}).get("apps", {})
    for app in REQUIRED_APPS:
        ap = f"color.palette.accent.{app}"
        tp = f"color.palette.titlebarTint.{app}"
        if ap not in tokens:
            problems.append(f"{ap}: missing app accent token")
            continue
        accent = resolve_token_value(ap, tokens)
        if app in pal_apps and accent.lower() != pal_apps[app]["accent"].lower():
            problems.append(f"{ap}: {accent} does not match assets/icons/palette.json ({pal_apps[app]['accent']})")
        for theme in RENDERED_THEMES:
            tb_path = f"color.theme.{theme}.surface.titlebar"
            if tb_path in tokens:
                tb = resolve_token_value(tb_path, tokens)
                ratio = contrast_ratio(accent, tb)
                if ratio < 3.0:
                    problems.append(
                        f"{ap} ({accent}) on {theme} titlebar ({tb}) is {ratio:.2f}:1 (< 3.0:1)"
                    )
        if tp not in tokens:
            problems.append(f"{tp}: missing colorful titlebar tint token")
        else:
            tint = resolve_token_value(tp, tokens)
            if app in pal_apps and tint.lower() != pal_apps[app]["dark"].lower():
                problems.append(f"{tp}: {tint} does not match assets/icons/palette.json dark ({pal_apps[app]['dark']})")
            on_accent = resolve_token_value("color.theme.colorful.text.onAccent", tokens)
            ratio = contrast_ratio(on_accent, tint)
            if ratio < 4.5:
                problems.append(f"colorful titlebar text ({on_accent}) on {tp} ({tint}) is {ratio:.2f}:1 (< 4.5:1)")

    # 4. Verify UI font family & 9 pt fit criterion.
    fm = ext.get("fontMetricsAt9pt", {})
    chosen = fm.get("chosenFamily")
    ui_family = resolve_token_value("font.family.ui", tokens) if "font.family.ui" in tokens else []
    if not ui_family or ui_family[0] != chosen or chosen != "Selawik":
        problems.append(f"font.family.ui: primary font {ui_family[:1]!r} must match chosen OFL font 'Selawik'")
    ref = fm.get("reference", {})
    segoe = ref.get("segoeUi", {})
    chosen_m = ref.get("selawik", {})
    if not segoe or not chosen_m:
        problems.append("fontMetricsAt9pt: missing segoeUi or selawik 9 pt measurements")
    else:
        max_lh = fm.get("maxLineHeightPx", 18)
        max_ratio = fm.get("maxAvgLowerAdvanceRatioVsSegoe", 1.05)
        if chosen_m.get("lineHeightPx", 999) > max_lh:
            problems.append(f"fontMetricsAt9pt: chosen lineHeightPx {chosen_m.get('lineHeightPx')} exceeds {max_lh}")
        ratio = chosen_m.get("avgLowerAdvancePx", 999) / segoe.get("avgLowerAdvancePx", 1)
        if ratio > max_ratio:
            problems.append(f"fontMetricsAt9pt: advance width ratio {ratio:.3f} exceeds allowance {max_ratio:.3f}")
        ctrl_h = fm.get("referenceControlHeightPx", 0)
        if chosen_m.get("lineHeightPx", 999) > ctrl_h:
            problems.append(f"fontMetricsAt9pt: 9 pt lineHeightPx exceeds reference control height {ctrl_h}px")

    # 5. Spacing scale must not use a 1px catch-all unit; size bindings must match inventory bounds.
    for sp_path, sp_leaf in sorted(tokens.items()):
        if sp_path.startswith("spacing."):
            px = parse_px(resolve_token_value(sp_path, tokens))
            if px != 0 and px < 2:
                problems.append(f"{sp_path}: spacing value {px}px uses sub-2px catch-all unit")
    bindings = ext.get("inventorySizeBindings", {})
    if not bindings:
        problems.append("$extensions.inventorySizeBindings: missing measured control/region height bindings")
    if inventory_root is not None:
        cache: dict[str, dict[str, dict]] = {}
        for tok_path, bind in sorted(bindings.items()):
            if tok_path not in tokens:
                problems.append(f"{tok_path}: size binding refers to missing token")
                continue
            resolved_px = parse_px(resolve_token_value(tok_path, tokens))
            rel_file = bind["file"]
            if rel_file not in cache:
                raw = json.loads((inventory_root / rel_file).read_text(encoding="utf-8"))
                cache[rel_file] = {r["id"]: r for r in raw if isinstance(r, dict) and isinstance(r.get("id"), str)}
            rec = cache[rel_file].get(bind["id"])
            if rec is None or not isinstance(rec.get("bounds"), dict):
                problems.append(f"{tok_path}: cited inventory record {bind['id']} not found with bounds in {rel_file}")
                continue
            dim = bind["dimension"]
            actual = rec["bounds"].get(dim)
            if actual != resolved_px:
                problems.append(
                    f"{tok_path}: resolved {resolved_px}px does not match {bind['id']} bounds.{dim} ({actual}px)"
                )

    # 6. High-contrast system roles tested against both light and dark Windows system palettes.
    light_hc = {
        "Canvas": "#ffffff", "CanvasText": "#000000", "ButtonFace": "#ffffff", "ButtonText": "#000000",
        "ButtonBorder": "#000000", "Highlight": "#000080", "HighlightText": "#ffffff",
        "GrayText": "#600000", "LinkText": "#00009f",
    }
    dark_hc = {
        "Canvas": "#000000", "CanvasText": "#ffffff", "ButtonFace": "#000000", "ButtonText": "#ffffff",
        "ButtonBorder": "#ffffff", "Highlight": "#1aebff", "HighlightText": "#000000",
        "GrayText": "#3ff23f", "LinkText": "#ffff00",
    }
    for pal_name, pal in (("light-hc", light_hc), ("dark-hc", dark_hc)):
        for pr in validate_high_contrast_palette(tokens, pal):
            problems.append(f"{pal_name}: {pr}")

    # 7. Verify design/SPEC.md documents the key resolved values, font choice, themes and contrast rules.
    if spec_text is not None:
        required_mentions = (
            "## Tokens",
            "Dark Gray", "Black", "White", "Use system setting", "Colorful",
            "Selawik", "Plus Jakarta Sans", "OFL-1.1",
            "D02 T02 §5", "D03 T01 §13",
            "CanvasText", "HighlightText", "ButtonBorder", "GrayText",
            "shell.region.titlebar", "word.home.clipboard.paste", "word.home.clipboard.cut",
        )
        for token_str in required_mentions:
            if token_str not in spec_text:
                problems.append(f"design/SPEC.md: missing required documentation of {token_str!r}")
        for app in REQUIRED_APPS:
            accent = resolve_token_value(f"color.palette.accent.{app}", tokens)
            if accent.lower() not in spec_text.lower():
                problems.append(f"design/SPEC.md: missing resolved accent {accent} for {app}")

    return problems
