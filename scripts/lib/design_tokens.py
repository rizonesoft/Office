# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""W3C DTCG 2025.10 design token validator, theme preference resolver and WCAG contrast checker (D02 T02 §1)."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[2]
TOKENS_PATH = ROOT / "design" / "tokens" / "tokens.json"
PALETTE_PATH = ROOT / "assets" / "icons" / "palette.json"
OPTIONS_PATH = ROOT / "design" / "inventory" / "word" / "options.json"
SPEC_PATH = ROOT / "design" / "SPEC.md"

RENDERED_THEMES = ("white", "colorful", "dark-gray", "black")
PREFERENCES = ("dark-gray", "black", "white", "use-system-setting", "colorful")
EXPECTED_PREFERENCE_TARGETS = {
    "dark-gray": ("fixed", "dark-gray", "dark-gray"),
    "black": ("fixed", "black", "black"),
    "white": ("fixed", "white", "white"),
    "colorful": ("fixed", "colorful", "colorful"),
    "use-system-setting": ("system", "colorful", "black"),
}
EXPECTED_HIGH_CONTRAST_ROLES = {
    "surface.canvas": "Canvas",
    "surface.base": "Canvas",
    "surface.ribbon": "Canvas",
    "surface.titlebar": "Canvas",
    "surface.elevated": "Canvas",
    "surface.subtle": "ButtonFace",
    "surface.selection": "Highlight",
    "text.primary": "CanvasText",
    "text.secondary": "CanvasText",
    "text.disabled": "GrayText",
    "text.onAccent": "HighlightText",
    "text.onSelection": "HighlightText",
    "text.onButton": "ButtonText",
    "text.link": "LinkText",
    "border.subtle": "ButtonBorder",
    "border.default": "ButtonBorder",
    "border.strong": "ButtonBorder",
    "border.focus": "Highlight",
    "icon.default": "ButtonText",
    "icon.onCanvas": "CanvasText",
    "icon.onSelection": "HighlightText",
}
REQUIRED_SCALE_TOKENS = {
    "radius.none": "dimension",
    "radius.sm": "dimension",
    "radius.md": "dimension",
    "radius.lg": "dimension",
    "radius.pill": "dimension",
    "typography.caption": "typography",
    "typography.body": "typography",
    "typography.bodyStrong": "typography",
    "typography.subtitle": "typography",
    "typography.title": "typography",
    "typography.display": "typography",
    "elevation.none": "shadow",
    "elevation.tooltip": "shadow",
    "elevation.flyout": "shadow",
    "elevation.dialog": "shadow",
    "motion.duration.instant": "duration",
    "motion.duration.fast": "duration",
    "motion.duration.normal": "duration",
    "motion.duration.slow": "duration",
    "motion.easing.standard": "cubicBezier",
    "motion.easing.decelerate": "cubicBezier",
    "motion.easing.accelerate": "cubicBezier",
    "font.family.ui": "fontFamily",
    "font.family.brand": "fontFamily",
    "font.family.mono": "fontFamily",
    "font.weight.regular": "fontWeight",
    "font.weight.medium": "fontWeight",
    "font.weight.semibold": "fontWeight",
    "font.weight.bold": "fontWeight",
    "font.size.caption": "dimension",
    "font.size.body": "dimension",
    "font.size.bodyLarge": "dimension",
    "font.size.subtitle": "dimension",
    "font.size.title": "dimension",
    "font.size.display": "dimension",
    "font.lineHeight.tight": "number",
    "font.lineHeight.normal": "number",
    "font.lineHeight.relaxed": "number",
    "spacing.0": "dimension",
    "spacing.0-5": "dimension",
    "spacing.1": "dimension",
    "spacing.1-5": "dimension",
    "spacing.2": "dimension",
    "spacing.3": "dimension",
    "spacing.4": "dimension",
    "spacing.5": "dimension",
    "spacing.6": "dimension",
    "spacing.7": "dimension",
    "spacing.8": "dimension",
    "spacing.10": "dimension",
    "spacing.11": "dimension",
    "spacing.12": "dimension",
    "spacing.14": "dimension",
    "spacing.15": "dimension",
    "spacing.16": "dimension",
    "spacing.19": "dimension",
    "spacing.24": "dimension",
    "spacing.25": "dimension",
    "spacing.40": "dimension",
    "spacing.80": "dimension",
}
REQUIRED_SURFACES = ("canvas", "base", "ribbon", "titlebar", "elevated", "subtle")
REQUIRED_TEXT = ("primary", "secondary", "disabled", "onAccentFill", "onSelection", "link")
REQUIRED_BORDERS = ("subtle", "default", "strong", "focus")
REQUIRED_APPS = ("write", "grid", "stage", "flow", "plan", "mail")
REQUIRED_GROUPS = ("color", "font", "typography", "spacing", "size", "radius", "elevation", "motion")
REQUIRED_SIZE_BINDINGS = (
    "size.statusbarHeight",
    "size.ribbonControlSmallHeight",
    "size.menuItemHeight",
    "size.menuItemSpaciousHeight",
    "size.tabRowHeight",
    "size.messageBarHeight",
    "size.titlebarHeight",
    "size.ribbonControlLargeHeight",
    "size.ribbonGroupHeight",
    "size.ribbonAreaHeight",
    "size.backstageNavWidth",
    "size.taskPaneDefaultWidth",
)
REQUIRED_SCALE_TOKENS.update({k: "dimension" for k in REQUIRED_SIZE_BINDINGS})
VALID_DTCG_TYPES = frozenset({
    "color", "dimension", "fontFamily", "fontWeight", "duration", "cubicBezier", "number", "shadow", "typography",
})
SYSTEM_COLOR_KEYWORDS = frozenset({
    "Canvas", "CanvasText", "ButtonFace", "ButtonText", "ButtonBorder",
    "Highlight", "HighlightText", "GrayText", "LinkText",
})
ALIAS_RE = re.compile(r"^\{([A-Za-z0-9_.-]+)\}$")
HEX6_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
THEME_SETTING_ID = "word.options.general.personalize-your-copy-of-microsoft-office.office-theme"


def _is_number(val) -> bool:
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        return False
    try:
        return math.isfinite(float(val))
    except OverflowError:
        return False


def _safe_repr(val) -> str:
    try:
        return repr(val)
    except ValueError:
        if isinstance(val, int):
            return f"<int ({val.bit_length()} bits)>"
        return f"<{type(val).__name__}>"


def validate_color_object(val, path: str) -> list[str]:
    """Validate a W3C DTCG 2025.10 color value object ({colorSpace, components, hex, optional alpha})."""
    if not isinstance(val, dict):
        return [f"{path}: DTCG 2025.10 color value must be an object, got {type(val).__name__}"]
    problems: list[str] = []
    if val.get("colorSpace") != "srgb":
        problems.append(f"{path}: colorSpace must be 'srgb', got {val.get('colorSpace')!r}")
    comps = val.get("components")
    if not isinstance(comps, list) or len(comps) != 3 or not all(_is_number(c) and 0.0 <= c <= 1.0 for c in comps):
        problems.append(f"{path}: components must be 3 numbers in [0, 1]")
    alpha = val.get("alpha", 1.0)
    if not _is_number(alpha) or not (0.0 <= alpha <= 1.0):
        problems.append(f"{path}: alpha {alpha!r} must be in [0, 1]")
    hx = val.get("hex")
    if not isinstance(hx, str) or not HEX6_RE.match(hx):
        problems.append(f"{path}: hex {hx!r} must be #rrggbb")
    elif not problems:
        raw = hx.lstrip("#")
        for i, comp in enumerate(comps):
            expected = int(raw[i * 2:i * 2 + 2], 16) / 255.0
            if abs(comp - expected) > 0.005:
                problems.append(f"{path}: srgb components {comps} do not match hex {hx}")
                break
    return problems


def validate_dimension_object(val, path: str) -> list[str]:
    """Validate a W3C DTCG 2025.10 dimension value object ({value, unit: 'px'})."""
    if not isinstance(val, dict) or not _is_number(val.get("value")) or val.get("unit") != "px":
        return [f"{path}: DTCG 2025.10 dimension must be {{value: number, unit: 'px'}}, got {val!r}"]
    return []


def validate_duration_object(val, path: str) -> list[str]:
    """Validate a W3C DTCG 2025.10 duration value object ({value, unit: 'ms'})."""
    if not isinstance(val, dict) or not _is_number(val.get("value")) or val["value"] < 0 or val.get("unit") != "ms":
        return [f"{path}: DTCG 2025.10 duration must be {{value: >=0, unit: 'ms'}}, got {val!r}"]
    return []


def color_hex(val: dict, *, require_opaque: bool = False, path: str = "") -> str:
    """Return #rrggbb from a DTCG 2025.10 color object; refuse non-opaque colors when require_opaque=True."""
    alpha = val.get("alpha", 1.0)
    if require_opaque and alpha != 1.0:
        raise ValueError(f"{path}: opaque color required (alpha=1.0), got alpha={alpha!r}")
    return val["hex"]


def relative_luminance(hex_color: str) -> float:
    """WCAG 2.2 relative luminance for an opaque #rrggbb colour."""
    if not isinstance(hex_color, str) or not HEX6_RE.match(hex_color):
        raise ValueError(f"expected opaque #rrggbb hex colour, got {hex_color!r}")
    raw = hex_color.lstrip("#")
    channels = []
    for i in (0, 2, 4):
        c = int(raw[i:i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 2.2 contrast ratio between two opaque #rrggbb colours."""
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


def resolve_theme_preference(
    preference: str | None,
    *,
    os_scheme: str = "light",
    forced_colors: bool = False,
    tokens: dict | None = None,
) -> dict:
    """Resolve a saved office-theme preference into the active rendered theme without mutating the saved preference."""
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
    prefs_meta = ext.get("preferences", {})
    entry = prefs_meta.get(pref, {})
    if pref == "use-system-setting":
        light_theme = entry.get("lightTheme", "colorful")
        dark_theme = entry.get("darkTheme", "black")
        active = light_theme if os_scheme == "light" else dark_theme
    else:
        active = entry.get("theme", pref)
    if active not in RENDERED_THEMES:
        raise ValueError(f"preference {pref!r} resolved to unknown rendered theme {active!r}")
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
    path.write_text(json.dumps({"officeTheme": preference}, indent=2) + "\n", encoding="utf-8")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    val = loaded.get("officeTheme")
    if val not in PREFERENCES:
        raise ValueError(f"corrupt persisted theme preference {val!r}")
    return val


def resolve_high_contrast(data: dict, system_palette: dict[str, str]) -> dict[str, str]:
    """Resolve $extensions['com.rizonesoft.office'].highContrastRoles against a concrete Windows system palette."""
    hc = data.get("$extensions", {}).get("com.rizonesoft.office", {}).get("highContrastRoles", {})
    if not isinstance(hc, dict) or not hc:
        raise ValueError("$extensions.com.rizonesoft.office.highContrastRoles: missing high-contrast role map")
    resolved: dict[str, str] = {}
    for group in ("surface", "text", "border", "icon"):
        sub = hc.get(group)
        if not isinstance(sub, dict):
            raise ValueError(f"highContrastRoles.{group}: missing role group")
        for key, kw in sorted(sub.items()):
            role = f"{group}.{key}"
            if not isinstance(kw, str) or kw not in SYSTEM_COLOR_KEYWORDS:
                raise ValueError(f"highContrastRoles.{role}: {kw!r} is not an allowed CSS Color 4 system colour keyword")
            if kw not in system_palette:
                raise KeyError(f"highContrastRoles.{role}: system palette missing keyword {kw!r}")
            resolved[role] = system_palette[kw]
    return resolved


def read_ttf_metrics_at_12px(path: Path) -> dict[str, float]:
    """Read UPM, cap height, x-height, win line box and average a-z advance at 9 pt (12 px at 96 DPI) using stdlib only."""
    raw = path.read_bytes()
    if len(raw) < 12 or raw[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        raise ValueError(f"{path}: not a valid TrueType/OpenType font header")
    try:
        _, num_tables = struct.unpack(">IH", raw[:6])
        if len(raw) < 12 + num_tables * 16:
            raise ValueError(f"{path}: truncated TrueType table directory")
        tables: dict[str, tuple[int, int]] = {}
        for i in range(num_tables):
            off = 12 + i * 16
            tag = raw[off:off + 4].decode("ascii", errors="replace")
            t_off, t_len = struct.unpack(">II", raw[off + 8:off + 16])
            tables[tag] = (t_off, t_len)
        for req in ("head", "hhea", "OS/2", "cmap", "hmtx"):
            if req not in tables:
                raise ValueError(f"{path}: missing required TrueType table {req!r}")

        head_off = tables["head"][0]
        upm = struct.unpack(">H", raw[head_off + 18:head_off + 20])[0]
        if upm <= 0:
            raise ValueError(f"{path}: invalid unitsPerEm {upm}")
        hhea_off = tables["hhea"][0]
        num_hmetrics = struct.unpack(">H", raw[hhea_off + 34:hhea_off + 36])[0]
        if num_hmetrics <= 0:
            raise ValueError(f"{path}: invalid numberOfHMetrics {num_hmetrics}")

        os2_off, os2_len = tables["OS/2"]
        os2_ver = struct.unpack(">H", raw[os2_off:os2_off + 2])[0]
        win_asc, win_desc = struct.unpack(">HH", raw[os2_off + 74:os2_off + 78])
        x_height = struct.unpack(">h", raw[os2_off + 86:os2_off + 88])[0] if os2_ver >= 2 and os2_len >= 90 else 0
        cap_height = struct.unpack(">h", raw[os2_off + 88:os2_off + 90])[0] if os2_ver >= 2 and os2_len >= 90 else 0

        # Parse cmap format 4 subtable (Windows Unicode BMP or Unicode platform).
        cmap_off = tables["cmap"][0]
        cmap_count = struct.unpack(">H", raw[cmap_off + 2:cmap_off + 4])[0]
        sub_off = None
        for i in range(cmap_count):
            rec = cmap_off + 4 + i * 8
            pid, eid, rel = struct.unpack(">HHI", raw[rec:rec + 8])
            fmt = struct.unpack(">H", raw[cmap_off + rel:cmap_off + rel + 2])[0]
            if fmt == 4 and (pid == 3 and eid in (1, 10) or pid == 0):
                sub_off = cmap_off + rel
                break
        if sub_off is None:
            raise ValueError(f"{path}: no format-4 Unicode cmap subtable found")
        seg_count = struct.unpack(">H", raw[sub_off + 6:sub_off + 8])[0] // 2
        end_off = sub_off + 14
        start_off = end_off + seg_count * 2 + 2
        delta_off = start_off + seg_count * 2
        range_off = delta_off + seg_count * 2
        end_codes = struct.unpack(f">{seg_count}H", raw[end_off:end_off + seg_count * 2])
        start_codes = struct.unpack(f">{seg_count}H", raw[start_off:start_off + seg_count * 2])
        id_deltas = struct.unpack(f">{seg_count}h", raw[delta_off:delta_off + seg_count * 2])
        id_ranges = struct.unpack(f">{seg_count}H", raw[range_off:range_off + seg_count * 2])

        def glyph_for(cp: int) -> int:
            for idx in range(seg_count):
                if start_codes[idx] <= cp <= end_codes[idx]:
                    if id_ranges[idx] == 0:
                        return (cp + id_deltas[idx]) & 0xFFFF
                    ptr = range_off + idx * 2 + id_ranges[idx] + (cp - start_codes[idx]) * 2
                    gid = struct.unpack(">H", raw[ptr:ptr + 2])[0]
                    return (gid + id_deltas[idx]) & 0xFFFF if gid else 0
            return 0

        hmtx_off = tables["hmtx"][0]
        last_adv = struct.unpack(">H", raw[hmtx_off + (num_hmetrics - 1) * 4:hmtx_off + (num_hmetrics - 1) * 4 + 2])[0]
        advances = []
        for ch in "abcdefghijklmnopqrstuvwxyz":
            gid = glyph_for(ord(ch))
            if gid < num_hmetrics:
                adv = struct.unpack(">H", raw[hmtx_off + gid * 4:hmtx_off + gid * 4 + 2])[0]
            else:
                adv = last_adv
            advances.append(adv)
        scale = 12.0 / upm
        return {
            "unitsPerEm": upm,
            "capHeightPx": round(cap_height * scale, 2),
            "xHeightPx": round(x_height * scale, 2),
            "avgLowerAdvancePx": round((sum(advances) / len(advances)) * scale, 2),
            "lineHeightPx": round((win_asc + win_desc) * scale, 2),
        }
    except (struct.error, IndexError, ZeroDivisionError) as exc:
        raise ValueError(f"{path}: malformed TrueType font: {exc}") from exc


def validate_high_contrast_palette(data: dict, system_palette: dict[str, str]) -> list[str]:
    """Validate that high-contrast roles match the documented system keywords and preserve contrast on every surface."""
    problems: list[str] = []
    try:
        resolved = resolve_high_contrast(data, system_palette)
    except (ValueError, KeyError) as exc:
        return [str(exc)]
    hc = data.get("$extensions", {}).get("com.rizonesoft.office", {}).get("highContrastRoles", {})
    for role, expected_kw in EXPECTED_HIGH_CONTRAST_ROLES.items():
        grp, key = role.split(".", 1)
        actual_kw = hc.get(grp, {}).get(key) if isinstance(hc.get(grp), dict) else None
        if actual_kw != expected_kw:
            problems.append(f"highContrastRoles.{role}: expected system keyword {expected_kw!r}, got {actual_kw!r}")
    if problems:
        return problems
    pairs: list[tuple[str, str, float]] = []
    for surf in ("surface.canvas", "surface.base", "surface.ribbon", "surface.titlebar", "surface.elevated"):
        pairs.append(("text.primary", surf, 4.5))
        pairs.append(("text.secondary", surf, 4.5))
        pairs.append(("text.disabled", surf, 3.0))
        pairs.append(("text.link", surf, 4.5))
        pairs.append(("icon.onCanvas", surf, 3.0))
        pairs.append(("border.subtle", surf, 3.0))
        pairs.append(("border.default", surf, 3.0))
        pairs.append(("border.strong", surf, 3.0))
        pairs.append(("border.focus", surf, 3.0))
    pairs.extend([
        ("text.onSelection", "surface.selection", 4.5),
        ("text.onAccent", "surface.selection", 4.5),
        ("text.onButton", "surface.subtle", 4.5),
        ("icon.default", "surface.subtle", 3.0),
        ("icon.onSelection", "surface.selection", 3.0),
        ("border.subtle", "surface.subtle", 3.0),
        ("border.default", "surface.subtle", 3.0),
        ("border.strong", "surface.subtle", 3.0),
    ])
    for fg_role, bg_role, minimum in pairs:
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
            problems.append(f"{path}: missing or invalid DTCG 2025.10 $type {ttype!r}")
            continue
        try:
            val = resolve_token_value(path, tokens)
        except (KeyError, ValueError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        if ttype == "color":
            problems.extend(validate_color_object(val, path))
        elif ttype == "dimension":
            problems.extend(validate_dimension_object(val, path))
        elif ttype == "duration":
            problems.extend(validate_duration_object(val, path))
        elif ttype == "fontFamily":
            if not isinstance(val, list) or not val or not all(isinstance(x, str) and x for x in val):
                problems.append(f"{path}: fontFamily must be a non-empty list of strings")
        elif ttype == "fontWeight":
            if not isinstance(val, int) or isinstance(val, bool) or not (100 <= val <= 900):
                problems.append(f"{path}: fontWeight {val!r} must be an integer 100..900")
        elif ttype == "number":
            if not _is_number(val):
                problems.append(f"{path}: number value {val!r} must be numeric")
        elif ttype == "cubicBezier":
            if not isinstance(val, list) or len(val) != 4 or not all(_is_number(x) for x in val):
                problems.append(f"{path}: cubicBezier must be a 4-number list")
        elif ttype == "shadow":
            req = ("color", "offsetX", "offsetY", "blur", "spread")
            if not isinstance(val, dict) or any(k not in val for k in req):
                problems.append(f"{path}: shadow must define {req}")
            else:
                problems.extend(validate_color_object(val["color"], f"{path}.color"))
                for dim_k in ("offsetX", "offsetY", "blur", "spread"):
                    problems.extend(validate_dimension_object(val[dim_k], f"{path}.{dim_k}"))
        elif ttype == "typography":
            req = ("fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing")
            if not isinstance(val, dict) or any(k not in val for k in req):
                problems.append(f"{path}: DTCG 2025.10 typography must define {req}")
            else:
                ff = val["fontFamily"]
                if not isinstance(ff, list) or not ff or not all(isinstance(x, str) and x for x in ff):
                    problems.append(f"{path}.fontFamily: must be a non-empty list of strings")
                problems.extend(validate_dimension_object(val["fontSize"], f"{path}.fontSize"))
                fw = val["fontWeight"]
                if not isinstance(fw, int) or isinstance(fw, bool) or not (100 <= fw <= 900):
                    problems.append(f"{path}.fontWeight: must be an integer 100..900, got {fw!r}")
                if not _is_number(val["lineHeight"]):
                    problems.append(f"{path}.lineHeight: must be numeric, got {val['lineHeight']!r}")
                problems.extend(validate_dimension_object(val["letterSpacing"], f"{path}.letterSpacing"))
    return problems


def _safe_inventory_path(inventory_root: Path, rel_file: str, label: str) -> tuple[Path | None, str | None]:
    """Constrain a token-referenced inventory file path strictly inside <inventory_root>/design/inventory."""
    if not isinstance(rel_file, str) or not rel_file:
        return None, f"{label}: inventory file path must be a non-empty relative string"
    raw = Path(rel_file)
    if raw.is_absolute() or raw.drive or rel_file.startswith(("/", "\\")):
        return None, f"{label}: absolute or UNC path {rel_file!r} is refused"
    inv_dir = (inventory_root / "design" / "inventory").resolve()
    candidate = (inventory_root / raw).resolve()
    try:
        candidate.relative_to(inv_dir)
    except ValueError:
        return None, f"{label}: path {rel_file!r} escapes {inv_dir}"
    return candidate, None


def _check_spec_contrast_tables(spec_text: str, expected_surface_rows: dict, expected_app_rows: dict) -> list[str]:
    """Parse Markdown contrast tables in design/SPEC.md and verify every recorded ratio matches computed WCAG ratios."""
    problems: list[str] = []
    seen_surface: set[tuple[str, str]] = set()
    seen_apps: set[str] = set()
    for line in spec_text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[0] in RENDERED_THEMES and cells[1] in REQUIRED_SURFACES:
            key = (cells[0], cells[1])
            seen_surface.add(key)
            exp = expected_surface_rows[key]
            if cells[2] != exp["bg"] or cells[3] != exp["p_fg"] or cells[4] != exp["p_ratio"] or cells[5] != exp["s_fg"] or cells[6] != exp["s_ratio"]:
                problems.append(
                    f"design/SPEC.md surface row {key}: recorded {cells[2:]} does not match computed "
                    f"{[exp['bg'], exp['p_fg'], exp['p_ratio'], exp['s_fg'], exp['s_ratio']]}"
                )
        elif len(cells) == 7 and cells[0].lower() in REQUIRED_APPS:
            app = cells[0].lower()
            seen_apps.add(app)
            exp = expected_app_rows[app]
            if cells[1:] != exp:
                problems.append(f"design/SPEC.md app accent row {app}: recorded {cells[1:]} does not match computed {exp}")
    for key in sorted(expected_surface_rows):
        if key not in seen_surface:
            problems.append(f"design/SPEC.md: missing contrast table row for theme {key[0]} surface {key[1]}")
    for app in REQUIRED_APPS:
        if app not in seen_apps:
            problems.append(f"design/SPEC.md: missing accent contrast table row for app {app}")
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

    ext = data.get("$extensions", {}).get("com.rizonesoft.office", {})

    # 0. Verify all required scale tokens exist with their exact DTCG $type.
    for req_path, req_type in REQUIRED_SCALE_TOKENS.items():
        if req_path not in tokens:
            problems.append(f"{req_path}: missing required scale token")
        elif tokens[req_path].get("$type") != req_type:
            problems.append(f"{req_path}: expected $type {req_type!r}, got {tokens[req_path].get('$type')!r}")

    # 1. Verify all 5 captured office-theme choices in word/options.json match their documented targets on both OS schemes.
    prefs = ext.get("preferences", {})
    for pref, (exp_mode, exp_light, exp_dark) in EXPECTED_PREFERENCE_TARGETS.items():
        entry = prefs.get(pref)
        if not isinstance(entry, dict):
            problems.append(f"$extensions.preferences.{pref}: missing mapping for captured office-theme choice")
            continue
        if entry.get("mode") != exp_mode:
            problems.append(f"$extensions.preferences.{pref}: expected mode {exp_mode!r}, got {entry.get('mode')!r}")
        for scheme, expected_active in (("light", exp_light), ("dark", exp_dark)):
            try:
                res = resolve_theme_preference(pref, os_scheme=scheme, forced_colors=False, tokens=data)
                if res["activeTheme"] != expected_active:
                    problems.append(
                        f"$extensions.preferences.{pref} on {scheme} OS: expected activeTheme {expected_active!r}, "
                        f"got {res['activeTheme']!r}"
                    )
                hc_res = resolve_theme_preference(pref, os_scheme=scheme, forced_colors=True, tokens=data)
                if hc_res["activeTheme"] != "high-contrast" or hc_res["savedPreference"] != pref:
                    problems.append(f"$extensions.preferences.{pref}: forced-colours override failed")
            except ValueError as exc:
                problems.append(str(exc))
    if options_records is not None:
        child_ids = {
            r["id"] for r in options_records
            if isinstance(r, dict) and r.get("parent") == THEME_SETTING_ID and isinstance(r.get("id"), str)
        }
        mapped_ids = {v.get("inventoryId") for v in prefs.values() if isinstance(v, dict)}
        for missing_id in sorted(child_ids - mapped_ids):
            problems.append(f"office-theme choice {missing_id} is not mapped in tokens.json $extensions.preferences")

    # 2. Verify all 4 rendered themes define required opaque surfaces/text/borders and pass WCAG 4.5:1 body text.
    expected_surface_rows: dict[tuple[str, str], dict] = {}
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
        try:
            primary_fg = color_hex(resolve_token_value(f"color.theme.{theme}.text.primary", tokens), require_opaque=True,
                                   path=f"color.theme.{theme}.text.primary")
            secondary_fg = color_hex(resolve_token_value(f"color.theme.{theme}.text.secondary", tokens), require_opaque=True,
                                     path=f"color.theme.{theme}.text.secondary")
        except ValueError as exc:
            problems.append(str(exc))
            continue
        for srole in REQUIRED_SURFACES:
            spath = f"color.theme.{theme}.surface.{srole}"
            try:
                bg = color_hex(resolve_token_value(spath, tokens), require_opaque=True, path=spath)
            except ValueError as exc:
                problems.append(str(exc))
                continue
            p_ratio = contrast_ratio(primary_fg, bg)
            s_ratio = contrast_ratio(secondary_fg, bg)
            expected_surface_rows[(theme, srole)] = {
                "bg": bg, "p_fg": primary_fg, "p_ratio": f"{p_ratio:.2f}:1",
                "s_fg": secondary_fg, "s_ratio": f"{s_ratio:.2f}:1",
            }
            if p_ratio < 4.5:
                problems.append(f"theme {theme}: text.primary ({primary_fg}) on surface.{srole} ({bg}) is {p_ratio:.2f}:1 (< 4.5:1)")
            if s_ratio < 4.5:
                problems.append(f"theme {theme}: text.secondary ({secondary_fg}) on surface.{srole} ({bg}) is {s_ratio:.2f}:1 (< 4.5:1)")

    # 3. Verify all 6 app accents & accentFills match assets/icons/palette.json byte-for-byte, reach >= 3.0:1 on
    #    every neutral titlebar, and reach >= 4.5:1 for text.onAccentFill on every app accentFill.
    pal_apps = (palette_data or {}).get("apps", {}) if palette_data is not None else None
    expected_app_rows: dict[str, list[str]] = {}
    for app in REQUIRED_APPS:
        ap = f"color.palette.accent.{app}"
        fp = f"color.palette.accentFill.{app}"
        if ap not in tokens:
            problems.append(f"{ap}: missing app accent token")
            continue
        if fp not in tokens:
            problems.append(f"{fp}: missing app accentFill token")
            continue
        try:
            accent = color_hex(resolve_token_value(ap, tokens), require_opaque=True, path=ap)
            fill = color_hex(resolve_token_value(fp, tokens), require_opaque=True, path=fp)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if pal_apps is not None:
            if app not in pal_apps:
                problems.append(f"assets/icons/palette.json: missing canonical app entry {app!r}")
            else:
                if accent != pal_apps[app]["accent"]:
                    problems.append(f"{ap}: {accent} does not match assets/icons/palette.json ({pal_apps[app]['accent']})")
                if fill != pal_apps[app]["dark"]:
                    problems.append(f"{fp}: {fill} does not match assets/icons/palette.json dark ({pal_apps[app]['dark']})")
        tb_ratios: dict[str, float] = {}
        for theme in RENDERED_THEMES:
            tb_path = f"color.theme.{theme}.surface.titlebar"
            if tb_path in tokens:
                try:
                    tb = color_hex(resolve_token_value(tb_path, tokens), require_opaque=True, path=tb_path)
                except ValueError as exc:
                    problems.append(str(exc))
                    continue
                ratio = contrast_ratio(accent, tb)
                tb_ratios[theme] = ratio
                if ratio < 3.0:
                    problems.append(f"{ap} ({accent}) on {theme} titlebar ({tb}) is {ratio:.2f}:1 (< 3.0:1)")
            on_fill_path = f"color.theme.{theme}.text.onAccentFill"
            if on_fill_path in tokens:
                try:
                    on_fill = color_hex(resolve_token_value(on_fill_path, tokens), require_opaque=True, path=on_fill_path)
                except ValueError as exc:
                    problems.append(str(exc))
                    continue
                fratio = contrast_ratio(on_fill, fill)
                if fratio < 4.5:
                    problems.append(f"theme {theme}: text.onAccentFill ({on_fill}) on {fp} ({fill}) is {fratio:.2f}:1 (< 4.5:1)")
        if all(k in tb_ratios for k in ("white", "dark-gray", "black")) and "color.theme.colorful.text.onAccentFill" in tokens:
            on_col = resolve_token_value("color.theme.colorful.text.onAccentFill", tokens)["hex"]
            expected_app_rows[app] = [
                accent,
                f"{tb_ratios['white']:.2f}:1",
                f"{tb_ratios['dark-gray']:.2f}:1",
                f"{tb_ratios['black']:.2f}:1",
                fill,
                f"{contrast_ratio(on_col, fill):.2f}:1",
            ]

    # 4. Verify UI font family & 9 pt fit criterion bound to resolved typography.body and actual inventory control bounds.
    fm = ext.get("fontMetricsAt9pt")
    if not isinstance(fm, dict):
        problems.append("fontMetricsAt9pt: must be an object")
        fm = {}
    chosen = fm.get("chosenFamily")
    ui_family = resolve_token_value("font.family.ui", tokens) if "font.family.ui" in tokens else []
    if not ui_family or ui_family[0] != chosen or chosen != "Selawik":
        problems.append(f"font.family.ui: primary font {ui_family[:1]!r} must match chosen OFL font 'Selawik'")
    body_typo = resolve_token_value("typography.body", tokens) if "typography.body" in tokens else {}
    body_size_px = body_typo.get("fontSize", {}).get("value", 999)
    body_lh = body_typo.get("lineHeight", 999)
    body_line_box_px = body_size_px * body_lh
    max_lh = fm.get("maxLineHeightPx", 18)
    if not _is_number(max_lh):
        problems.append(f"fontMetricsAt9pt.maxLineHeightPx: must be numeric, got {max_lh!r}")
    elif body_line_box_px > max_lh:
        problems.append(
            f"typography.body: resolved line box {body_line_box_px:.2f}px ({body_size_px}px * {body_lh}) "
            f"exceeds fit allowance {max_lh}px"
        )
    ref = fm.get("reference")
    if not isinstance(ref, dict):
        problems.append("fontMetricsAt9pt.reference: must be an object")
        ref = {}
    valid_refs: dict[str, dict] = {}
    for ref_key in ("segoeUi", "selawik", "plusJakartaSans"):
        entry = ref.get(ref_key)
        if not isinstance(entry, dict):
            problems.append(f"fontMetricsAt9pt.reference.{ref_key}: must be an object")
        else:
            valid_refs[ref_key] = entry
            for metric_field in ("unitsPerEm", "capHeightPx", "xHeightPx", "avgLowerAdvancePx", "lineHeightPx"):
                val = entry.get(metric_field)
                if not _is_number(val) or val <= 0:
                    problems.append(
                        f"fontMetricsAt9pt.reference.{ref_key}.{metric_field}: must be a finite number > 0, got {_safe_repr(val)}"
                    )
    if inventory_root is not None:
        for field_key, ref_key in (("chosenFontFile", "selawik"), ("brandFontFile", "plusJakartaSans")):
            rel_font = fm.get(field_key, "")
            font_root = (inventory_root / "design" / "fonts").resolve()
            raw_f = Path(rel_font) if isinstance(rel_font, str) and rel_font else None
            if raw_f is None or raw_f.is_absolute() or raw_f.drive or rel_font.startswith(("/", "\\")):
                problems.append(f"fontMetricsAt9pt.{field_key}: invalid relative font path {rel_font!r}")
                continue
            cand_f = (inventory_root / raw_f).resolve()
            try:
                cand_f.relative_to(font_root)
            except ValueError:
                problems.append(f"fontMetricsAt9pt.{field_key}: path {rel_font!r} escapes {font_root}")
                continue
            try:
                live = read_ttf_metrics_at_12px(cand_f)
            except (OSError, ValueError) as exc:
                problems.append(f"fontMetricsAt9pt.{field_key}: cannot measure {rel_font}: {exc}")
                continue
            if ref_key not in valid_refs:
                continue
            stored = valid_refs[ref_key]
            for metric_k, live_v in live.items():
                if stored.get(metric_k) != live_v:
                    problems.append(
                        f"fontMetricsAt9pt.reference.{ref_key}.{metric_k}: recorded {_safe_repr(stored.get(metric_k))} "
                        f"does not match live measurement {live_v!r} from {rel_font}"
                    )
    if "segoeUi" in valid_refs and "selawik" in valid_refs:
        segoe_adv = valid_refs["segoeUi"].get("avgLowerAdvancePx")
        selawik_adv = valid_refs["selawik"].get("avgLowerAdvancePx")
        max_ratio = fm.get("maxAvgLowerAdvanceRatioVsSegoe", 1.05)
        if not _is_number(max_ratio) or max_ratio <= 0:
            problems.append(f"fontMetricsAt9pt.maxAvgLowerAdvanceRatioVsSegoe: must be > 0, got {max_ratio!r}")
        elif _is_number(segoe_adv) and segoe_adv > 0 and _is_number(selawik_adv) and selawik_adv > 0:
            ratio = selawik_adv / segoe_adv
            if ratio > max_ratio:
                problems.append(f"fontMetricsAt9pt: advance width ratio {ratio:.3f} exceeds allowance {max_ratio:.3f}")
    if inventory_root is not None:
        ctrl_file = fm.get("referenceControlFile", "")
        ctrl_id = fm.get("referenceControlId", "")
        safe_ctrl, err = _safe_inventory_path(inventory_root, ctrl_file, "fontMetricsAt9pt.referenceControlFile")
        if err:
            problems.append(err)
        else:
            try:
                ctrl_records = json.loads(safe_ctrl.read_text(encoding="utf-8"))
                ctrl_rec = next((r for r in ctrl_records if isinstance(r, dict) and r.get("id") == ctrl_id), None)
            except (OSError, json.JSONDecodeError) as exc:
                problems.append(f"fontMetricsAt9pt.referenceControlFile: cannot read {ctrl_file}: {exc}")
                ctrl_rec = None
            if ctrl_rec is None or not isinstance(ctrl_rec.get("bounds"), dict):
                problems.append(f"fontMetricsAt9pt.referenceControlId: {ctrl_id!r} not found with bounds in {ctrl_file}")
            else:
                ctrl_h = ctrl_rec["bounds"].get("height", 0)
                if body_line_box_px > ctrl_h:
                    problems.append(
                        f"typography.body: resolved line box {body_line_box_px:.2f}px exceeds captured control "
                        f"{ctrl_id} height {ctrl_h}px"
                    )

    # 5. Spacing scale must not use a 1px catch-all unit; ALL REQUIRED_SIZE_BINDINGS must exist and match bounds.
    for sp_path in sorted(tokens):
        if sp_path.startswith("spacing."):
            px = resolve_token_value(sp_path, tokens)["value"]
            if px != 0 and px < 2:
                problems.append(f"{sp_path}: spacing value {px}px uses sub-2px catch-all unit")
    bindings = ext.get("inventorySizeBindings", {})
    if not isinstance(bindings, dict):
        problems.append("$extensions.inventorySizeBindings: must be an object")
        bindings = {}
    for req_tok in REQUIRED_SIZE_BINDINGS:
        if req_tok not in bindings:
            problems.append(f"$extensions.inventorySizeBindings: missing required binding for {req_tok}")
    if inventory_root is not None:
        cache: dict[Path, dict[str, dict]] = {}
        for tok_path, bind in sorted(bindings.items()):
            if tok_path not in tokens:
                problems.append(f"{tok_path}: size binding refers to missing token")
                continue
            resolved_px = resolve_token_value(tok_path, tokens)["value"]
            rel_file = bind.get("file", "") if isinstance(bind, dict) else ""
            safe_path, err = _safe_inventory_path(inventory_root, rel_file, tok_path)
            if err:
                problems.append(err)
                continue
            if safe_path not in cache:
                try:
                    raw = json.loads(safe_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    problems.append(f"{tok_path}: cannot read {rel_file}: {exc}")
                    continue
                cache[safe_path] = {r["id"]: r for r in raw if isinstance(r, dict) and isinstance(r.get("id"), str)}
            rec = cache[safe_path].get(bind.get("id"))
            if rec is None or not isinstance(rec.get("bounds"), dict):
                problems.append(f"{tok_path}: cited inventory record {bind.get('id')!r} not found with bounds in {rel_file}")
                continue
            dim_name = bind.get("dimension")
            actual = rec["bounds"].get(dim_name)
            if actual != resolved_px:
                problems.append(
                    f"{tok_path}: resolved {resolved_px}px does not match {bind['id']} bounds.{dim_name} ({actual}px)"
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
        for pr in validate_high_contrast_palette(data, pal):
            problems.append(f"{pal_name}: {pr}")

    # 7. Verify design/SPEC.md documents required topics AND every contrast table ratio matches computed values.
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
        if not problems:
            problems.extend(_check_spec_contrast_tables(spec_text, expected_surface_rows, expected_app_rows))

    return problems
