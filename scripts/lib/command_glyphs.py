# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validator for the Command Glyph Library Decision (D02 T02 §2).

Checks design/icons/command-glyphs.json against the pinned Fluent UI System Icons catalog
(design/icons/fluent-catalog-1.1.347.json), all currently captured inventory control and menuItem records under
design/inventory/, the design document docs/specs/2026-12-01-command-glyphs-design.md, design/tokens/tokens.json,
and THIRD-PARTY-NOTICES.md.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING = ROOT / "design" / "icons" / "command-glyphs.json"
DEFAULT_CATALOG = ROOT / "design" / "icons" / "fluent-catalog-1.1.347.json"
DEFAULT_INVENTORY = ROOT / "design" / "inventory"
DEFAULT_DOC = ROOT / "docs" / "specs" / "2026-12-01-command-glyphs-design.md"
DEFAULT_NOTICES = ROOT / "THIRD-PARTY-NOTICES.md"
DEFAULT_TOKENS = ROOT / "design" / "tokens" / "tokens.json"

ALLOWED_SIZES = frozenset({16, 20, 24, 32})
REQUIRED_VARIANTS = ("regular", "filled")
NO_GLYPH_REASONS = frozenset({
    "text-only",
    "input-field",
    "separator",
    "swatch-or-preview",
    "replaced-by-product",
})
ORIGINAL_GLYPH_RE = re.compile(r"^office_glyph_[a-z0-9_]+$")
SECTION_REF_RE = re.compile(r"^D\d{2} T\d{2} §\d+$")

REQUIRED_STATES = ("rest", "hover", "pressed", "checked", "disabled", "focus")
REQUIRED_FORCED_COLOURS = ("ButtonText", "HighlightText", "GrayText", "Highlight")
REQUIRED_DRAWING_MARKERS = ("viewBox", "stroke-linecap", "currentColor")
REQUIRED_MIT_LINES = (
    "MIT License",
    "Copyright (c) 2020 Microsoft Corporation",
    'Permission is hereby granted, free of charge, to any person obtaining a copy',
    'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR',
    "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE",
    "SOFTWARE.",
)


def _inventory_in_scope_ids(inventory_dir: Path) -> set[str]:
    ids: set[str] = set()
    for path in sorted(inventory_dir.rglob("*.json")):
        if path.name == "schema.json":
            continue
        data = json.loads(path.read_bytes().decode("utf-8"))
        if not isinstance(data, list):
            continue
        for rec in data:
            if isinstance(rec, dict) and rec.get("kind") in ("control", "menuItem") and isinstance(rec.get("id"), str):
                ids.add(rec["id"])
    return ids


def _extract_fluent_notice_section(notices_text: str) -> str:
    marker = "### Fluent UI System Icons"
    idx = notices_text.find(marker)
    if idx < 0:
        return ""
    rest = notices_text[idx + len(marker):]
    m = re.search(r"\n## |\n### ", rest)
    return marker + (rest[:m.start()] if m else rest)


def validate_command_glyphs(
    mapping_path: Path = DEFAULT_MAPPING,
    catalog_path: Path = DEFAULT_CATALOG,
    inventory_dir: Path = DEFAULT_INVENTORY,
    doc_path: Path = DEFAULT_DOC,
    notices_path: Path = DEFAULT_NOTICES,
    tokens_path: Path = DEFAULT_TOKENS,
) -> list[str]:
    """Return a list of validation problems (empty list means valid)."""
    problems: list[str] = []
    mapping = json.loads(Path(mapping_path).read_bytes().decode("utf-8"))
    catalog = json.loads(Path(catalog_path).read_bytes().decode("utf-8"))
    doc_text = Path(doc_path).read_bytes().decode("utf-8")
    notices_text = Path(notices_path).read_bytes().decode("utf-8")
    tokens = json.loads(Path(tokens_path).read_bytes().decode("utf-8"))

    pkg = catalog.get("package")
    ver = catalog.get("version")
    commit = catalog.get("commit")
    icons = catalog.get("icons", {})
    if pkg != "@fluentui/svg-icons" or not isinstance(ver, str) or not ver or not isinstance(commit, str) or not commit:
        problems.append("catalog metadata must pin @fluentui/svg-icons with non-empty version and commit")
    if mapping.get("package") != pkg or mapping.get("version") != ver or mapping.get("commit") != commit:
        problems.append("command-glyphs.json package/version/commit must match pinned catalog")
    if mapping.get("decisionDate") != "2026-10-20":
        problems.append("command-glyphs.json decisionDate must be 2026-10-20")

    records = mapping.get("records")
    if not isinstance(records, list):
        return problems + ["command-glyphs.json must hold a records list"]

    expected_ids = _inventory_in_scope_ids(Path(inventory_dir))
    seen_ids: set[str] = set()
    fluent_count = 0
    gap_count = 0
    gap_ids: set[str] = set()

    for rec in records:
        if not isinstance(rec, dict) or not isinstance(rec.get("id"), str):
            problems.append("command-glyphs.json contains a malformed record without string id")
            continue
        rid = rec["id"]
        if rid in seen_ids:
            problems.append(f"{rid}: duplicate record in command-glyphs.json")
            continue
        seen_ids.add(rid)
        disp = rec.get("disposition")
        if disp == "fluent":
            fluent_count += 1
            glyph = rec.get("glyph")
            size = rec.get("size")
            variants = rec.get("variants")
            if not isinstance(glyph, str) or glyph not in icons:
                problems.append(f"{rid}: fluent glyph {glyph!r} is not in pinned catalog {ver}")
                continue
            if size not in ALLOWED_SIZES:
                problems.append(f"{rid}: size {size!r} is not in {sorted(ALLOWED_SIZES)}")
                continue
            if not isinstance(variants, list) or tuple(variants) != REQUIRED_VARIANTS:
                problems.append(f"{rid}: variants must be {list(REQUIRED_VARIANTS)}, got {variants!r}")
                continue
            cat_entry = icons[glyph]
            for variant in REQUIRED_VARIANTS:
                avail = cat_entry.get(variant, ())
                if size not in avail:
                    problems.append(
                        f"{rid}: fluent glyph {glyph} lacks size {size} for variant {variant!r} in {ver}"
                    )
        elif disp == "gap":
            gap_count += 1
            size = rec.get("size")
            gid = rec.get("originalGlyphId")
            owner = rec.get("deliverySection")
            reason = rec.get("reason")
            if size not in ALLOWED_SIZES:
                problems.append(f"{rid}: gap size {size!r} is not in {sorted(ALLOWED_SIZES)}")
            if not isinstance(gid, str) or not ORIGINAL_GLYPH_RE.match(gid):
                problems.append(f"{rid}: gap originalGlyphId {gid!r} must match office_glyph_<slug>")
            else:
                gap_ids.add(gid)
            if not isinstance(owner, str) or not SECTION_REF_RE.match(owner):
                problems.append(f"{rid}: gap deliverySection {owner!r} must be a valid section reference")
            if not isinstance(reason, str) or not reason.strip():
                problems.append(f"{rid}: gap must carry a non-empty reason")
        elif disp == "no-glyph":
            reason = rec.get("reason")
            if reason not in NO_GLYPH_REASONS:
                problems.append(f"{rid}: no-glyph reason {reason!r} is not in {sorted(NO_GLYPH_REASONS)}")
            if "glyph" in rec:
                problems.append(f"{rid}: no-glyph record must not carry glyph")
        else:
            problems.append(f"{rid}: unknown disposition {disp!r}")

    missing_ids = sorted(expected_ids - seen_ids)
    extra_ids = sorted(seen_ids - expected_ids)
    if missing_ids:
        problems.append(
            f"command-glyphs.json is missing {len(missing_ids)} inventory record(s): {', '.join(missing_ids[:5])}"
        )
    if extra_ids:
        problems.append(
            f"command-glyphs.json has {len(extra_ids)} extra record(s) not in inventory: {', '.join(extra_ids[:5])}"
        )

    # Validate design document claims against pinned catalog, tokens, and computed metrics.
    glyph_bearing = fluent_count + gap_count
    pct_str = f"{(fluent_count / glyph_bearing * 100.0):.2f}%" if glyph_bearing else "0.00%"
    for required_text, label in (
        ("## Decision", "Decision heading"),
        ("2026-10-20", "decision date 2026-10-20"),
        ("Fluent UI System Icons", "chosen glyph library name"),
        (ver, f"pinned version {ver}"),
        (commit, f"pinned commit {commit}"),
        (pct_str, f"computed coverage percentage {pct_str}"),
        (str(len(records)), f"total mapped record count {len(records)}"),
    ):
        if required_text not in doc_text:
            problems.append(f"{doc_path}: missing {label}")
    for marker in REQUIRED_DRAWING_MARKERS:
        if marker not in doc_text:
            problems.append(f"{doc_path}: gap-glyph drawing rule missing {marker!r}")
    for state in REQUIRED_STATES:
        if f"| `{state}` |" not in doc_text:
            problems.append(f"{doc_path}: interactive state table missing state `{state}`")
    for role in REQUIRED_FORCED_COLOURS:
        if role not in doc_text:
            problems.append(f"{doc_path}: forced-colours mapping missing system colour `{role}`")
    for gid in sorted(gap_ids):
        if f"`{gid}`" not in doc_text:
            problems.append(f"{doc_path}: gap table missing original glyph ID `{gid}`")

    # Verify token paths cited in the colour treatment rule exist in design/tokens/tokens.json.
    white_theme = tokens.get("color", {}).get("theme", {}).get("white", {})
    for group, key in (
        ("text", "primary"),
        ("text", "secondary"),
        ("text", "disabled"),
        ("text", "onAccentFill"),
        ("text", "onSelection"),
        ("border", "focus"),
    ):
        if key not in white_theme.get(group, {}):
            problems.append(f"{tokens_path}: missing token color.theme.white.{group}.{key}")
    if "write" not in tokens.get("color", {}).get("palette", {}).get("accent", {}):
        problems.append(f"{tokens_path}: missing token color.palette.accent.write")

    # Validate THIRD-PARTY-NOTICES.md Fluent UI System Icons entry, version, commit, copyright, and full MIT text.
    fluent_section = _extract_fluent_notice_section(notices_text)
    if not fluent_section:
        problems.append(f"{notices_path}: missing '### Fluent UI System Icons' notice section")
    else:
        for needle, desc in (
            (ver, f"pinned version {ver}"),
            (commit, f"pinned commit {commit}"),
            ("- Licence: MIT", "SPDX Licence: MIT line"),
        ):
            if needle not in fluent_section:
                problems.append(f"{notices_path}: Fluent UI System Icons section missing {desc}")
        for mit_line in REQUIRED_MIT_LINES:
            if mit_line not in fluent_section:
                problems.append(f"{notices_path}: Fluent UI System Icons section missing MIT text {mit_line!r}")

    return problems
