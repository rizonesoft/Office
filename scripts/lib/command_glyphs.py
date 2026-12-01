# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validator for the Command Glyph Library Decision (D02 T02 §2).

Checks design/icons/command-glyphs.json against the independently pinned Fluent UI System Icons release
(@fluentui/svg-icons 1.1.347, commit a3de63245b4fa49c30e20d9838593a105affe774), all currently captured inventory
control and menuItem records under design/inventory/, the design document
docs/specs/2026-12-01-command-glyphs-design.md (including row-by-row state/token/forced-colours validation and gap
table alignment), design/tokens/tokens.json, todo/implementation-plan.md, and THIRD-PARTY-NOTICES.md (including the
full verbatim MIT licence text).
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
DEFAULT_PLAN = ROOT / "todo" / "implementation-plan.md"

EXPECTED_PACKAGE = "@fluentui/svg-icons"
EXPECTED_VERSION = "1.1.347"
EXPECTED_COMMIT = "a3de63245b4fa49c30e20d9838593a105affe774"
EXPECTED_DECISION_DATE = "2026-10-20"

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
SECTION_REF_RE = re.compile(r"\bD\d{2} T\d{2} §\d+\b")

# Expected per-state variant, required token key, and Windows forced-colours role in ### Interactive state rules.
EXPECTED_STATE_ROWS: dict[str, tuple[str, str, str]] = {
    "rest": ("`regular`", "text.primary", "`ButtonText`"),
    "hover": ("`regular`", "text.primary", "`HighlightText`"),
    "pressed": ("`filled`", "text.primary", "`HighlightText`"),
    "checked": ("`filled`", "color.palette.accent.<app>", "`HighlightText`"),
    "disabled": ("`regular`", "text.disabled", "`GrayText`"),
    "focus": ("`regular` (`filled` if checked)", "border.focus", "`Highlight`"),
}
REQUIRED_DRAWING_MARKERS = ("viewBox", "stroke-linecap", "currentColor")

EXPECTED_MIT_TEXT = """MIT License

Copyright (c) 2020 Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


def _is_valid_size(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value in ALLOWED_SIZES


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


def _valid_todo_sections(plan_path: Path) -> set[str]:
    text = plan_path.read_bytes().decode("utf-8")
    return set(SECTION_REF_RE.findall(text))


def _extract_fluent_notice_section(notices_text: str) -> str:
    norm = notices_text.replace("\r\n", "\n").replace("\r", "\n")
    head = re.search(r"(?m)^### Fluent UI System Icons[ \t]*$", norm)
    if not head:
        return ""
    rest = norm[head.end():]
    nxt = re.search(r"\n## |\n### ", rest)
    return head.group(0) + (rest[:nxt.start()] if nxt else rest)


def _extract_markdown_table(doc_text: str, heading: str) -> list[list[str]]:
    norm = doc_text.replace("\r\n", "\n").replace("\r", "\n")
    idx = norm.find(heading)
    if idx < 0:
        return []
    rows: list[list[str]] = []
    in_table = False
    for line in norm[idx:].splitlines()[1:]:
        stripped = line.strip()
        if stripped.startswith("#"):
            break
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped[1:-1].split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                in_table = True
                continue
            if in_table:
                rows.append(cells)
        elif in_table:
            break
    return rows


def _token_exists(token_ref: str, tokens: dict) -> bool:
    white = tokens.get("color", {}).get("theme", {}).get("white", {})
    palette = tokens.get("color", {}).get("palette", {})
    if token_ref.startswith("color.theme.<theme>."):
        parts = token_ref.split(".")[3:]
        cur = white
        for p in parts:
            if not isinstance(cur, dict) or p not in cur:
                return False
            cur = cur[p]
        return True
    if token_ref.startswith("color.palette.accent."):
        suffix = token_ref.split(".")[-1]
        if suffix == "<app>":
            return "write" in palette.get("accent", {})
        return suffix in palette.get("accent", {})
    if "." in token_ref:
        group, key = token_ref.split(".", 1)
        if group in ("text", "border", "surface"):
            return key in white.get(group, {})
    return False


def validate_command_glyphs(
    mapping_path: Path = DEFAULT_MAPPING,
    catalog_path: Path = DEFAULT_CATALOG,
    inventory_dir: Path = DEFAULT_INVENTORY,
    doc_path: Path = DEFAULT_DOC,
    notices_path: Path = DEFAULT_NOTICES,
    tokens_path: Path = DEFAULT_TOKENS,
    plan_path: Path = DEFAULT_PLAN,
) -> list[str]:
    """Return a list of validation problems (empty list means valid)."""
    problems: list[str] = []
    mapping = json.loads(Path(mapping_path).read_bytes().decode("utf-8"))
    catalog = json.loads(Path(catalog_path).read_bytes().decode("utf-8"))
    doc_text = Path(doc_path).read_bytes().decode("utf-8")
    notices_text = Path(notices_path).read_bytes().decode("utf-8")
    tokens = json.loads(Path(tokens_path).read_bytes().decode("utf-8"))
    valid_sections = _valid_todo_sections(Path(plan_path))

    # Independent pin verification (catalog and mapping must both match the expected pin constants).
    icons = catalog.get("icons", {})
    if (
        catalog.get("package") != EXPECTED_PACKAGE
        or catalog.get("version") != EXPECTED_VERSION
        or catalog.get("commit") != EXPECTED_COMMIT
    ):
        problems.append(
            f"catalog metadata must pin {EXPECTED_PACKAGE} {EXPECTED_VERSION} ({EXPECTED_COMMIT})"
        )
    if (
        mapping.get("package") != EXPECTED_PACKAGE
        or mapping.get("version") != EXPECTED_VERSION
        or mapping.get("commit") != EXPECTED_COMMIT
    ):
        problems.append(
            f"command-glyphs.json must pin {EXPECTED_PACKAGE} {EXPECTED_VERSION} ({EXPECTED_COMMIT})"
        )
    if mapping.get("decisionDate") != EXPECTED_DECISION_DATE:
        problems.append(f"command-glyphs.json decisionDate must be {EXPECTED_DECISION_DATE}")

    records = mapping.get("records")
    if not isinstance(records, list):
        return problems + ["command-glyphs.json must hold a records list"]

    expected_ids = _inventory_in_scope_ids(Path(inventory_dir))
    seen_ids: set[str] = set()
    fluent_count = 0
    gap_count = 0
    gaps_by_id: dict[str, tuple[int, str]] = {}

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
                problems.append(f"{rid}: fluent glyph {glyph!r} is not in pinned catalog {EXPECTED_VERSION}")
                continue
            if not _is_valid_size(size):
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
                        f"{rid}: fluent glyph {glyph} lacks size {size} for variant {variant!r} in {EXPECTED_VERSION}"
                    )
        elif disp == "gap":
            gap_count += 1
            size = rec.get("size")
            gid = rec.get("originalGlyphId")
            owner = rec.get("deliverySection")
            reason = rec.get("reason")
            if not _is_valid_size(size):
                problems.append(f"{rid}: gap size {size!r} is not in {sorted(ALLOWED_SIZES)}")
            if not isinstance(gid, str) or not ORIGINAL_GLYPH_RE.match(gid):
                problems.append(f"{rid}: gap originalGlyphId {gid!r} must match office_glyph_<slug>")
            if not isinstance(owner, str) or owner not in valid_sections:
                problems.append(f"{rid}: gap deliverySection {owner!r} is not a valid section in {plan_path.name}")
            if not isinstance(reason, str) or not reason.strip():
                problems.append(f"{rid}: gap must carry a non-empty reason")
            if isinstance(gid, str) and ORIGINAL_GLYPH_RE.match(gid) and _is_valid_size(size) and isinstance(owner, str):
                gaps_by_id.setdefault(gid, (size, owner))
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

    # Validate design document metadata, drawing rule, coverage, state table rows, and gap table rows.
    glyph_bearing = fluent_count + gap_count
    pct_str = f"{(fluent_count / glyph_bearing * 100.0):.2f}%" if glyph_bearing else "0.00%"
    for required_text, label in (
        ("## Decision", "Decision heading"),
        (EXPECTED_DECISION_DATE, f"decision date {EXPECTED_DECISION_DATE}"),
        ("Fluent UI System Icons", "chosen glyph library name"),
        (EXPECTED_VERSION, f"pinned version {EXPECTED_VERSION}"),
        (EXPECTED_COMMIT, f"pinned commit {EXPECTED_COMMIT}"),
        (pct_str, f"computed coverage percentage {pct_str}"),
        (str(len(records)), f"total mapped record count {len(records)}"),
    ):
        if required_text not in doc_text:
            problems.append(f"{doc_path}: missing {label}")
    for marker in REQUIRED_DRAWING_MARKERS:
        if marker not in doc_text:
            problems.append(f"{doc_path}: gap-glyph drawing rule missing {marker!r}")

    # Row-by-row validation of ### Interactive state rules (variant, token existence, forced-colours role).
    state_rows = _extract_markdown_table(doc_text, "### Interactive state rules")
    parsed_states: dict[str, list[str]] = {}
    for row in state_rows:
        if len(row) >= 4:
            parsed_states[row[0].strip("`")] = row
    for state, (exp_variant, exp_tok_hint, exp_fc) in EXPECTED_STATE_ROWS.items():
        row = parsed_states.get(state)
        if row is None:
            problems.append(f"{doc_path}: interactive state table missing state `{state}`")
            continue
        variant_cell, token_cell, fc_cell = row[1], row[2], row[3]
        if variant_cell != exp_variant:
            problems.append(f"{doc_path}: state `{state}` variant is {variant_cell!r}, expected {exp_variant!r}")
        if exp_fc not in fc_cell:
            problems.append(f"{doc_path}: state `{state}` forced-colours cell missing {exp_fc}")
        if exp_tok_hint not in token_cell:
            problems.append(f"{doc_path}: state `{state}` token cell missing {exp_tok_hint!r}")
        cited_tokens = re.findall(r"`([^`]+)`", token_cell)
        if not cited_tokens:
            problems.append(f"{doc_path}: state `{state}` token cell cites no tokens")
        for tok in cited_tokens:
            if not _token_exists(tok, tokens):
                problems.append(f"{doc_path}: state `{state}` cites unknown token `{tok}` not in {tokens_path.name}")

    # Row-by-row validation of ### Gap list (original glyphs to draw).
    gap_rows = _extract_markdown_table(doc_text, "### Gap list")
    doc_gaps: dict[str, str] = {}
    for row in gap_rows:
        if len(row) >= 3:
            doc_gaps[row[0].strip("`")] = row[2].strip("`")
    for gid, (_, owner) in sorted(gaps_by_id.items()):
        if gid not in doc_gaps:
            problems.append(f"{doc_path}: gap table missing original glyph ID `{gid}`")
        elif doc_gaps[gid] != owner:
            problems.append(f"{doc_path}: gap `{gid}` owner is `{doc_gaps[gid]}`, expected `{owner}`")

    # Validate THIRD-PARTY-NOTICES.md Fluent UI System Icons entry with full verbatim MIT text.
    fluent_section = _extract_fluent_notice_section(notices_text)
    if not fluent_section:
        problems.append(f"{notices_path}: missing '### Fluent UI System Icons' notice section")
    else:
        ver_lines = re.findall(r"(?m)^- Version:[ \t]*(.*)$", fluent_section)
        if len(ver_lines) != 1:
            problems.append(
                f"{notices_path}: Fluent UI System Icons section must declare exactly one '- Version:' line "
                f"(found {len(ver_lines)})"
            )
        else:
            ver_body = ver_lines[0].strip()
            ver_tok = ver_body.split()[0] if ver_body else ""
            if ver_tok != EXPECTED_VERSION:
                problems.append(
                    f"{notices_path}: Fluent UI System Icons '- Version:' declares {ver_tok!r}, "
                    f"expected {EXPECTED_VERSION!r}"
                )
            commit_tokens = re.findall(r"\bcommit\b", ver_body, flags=re.IGNORECASE)
            if len(commit_tokens) != 1:
                problems.append(
                    f"{notices_path}: Fluent UI System Icons '- Version:' must declare exactly one commit "
                    f"(found {len(commit_tokens)})"
                )
            else:
                commit_match = re.search(r"\bcommit[ \t]+`([0-9a-fA-F]+)`", ver_body, flags=re.IGNORECASE)
                declared_commit = commit_match.group(1) if commit_match else ""
                if declared_commit != EXPECTED_COMMIT:
                    problems.append(
                        f"{notices_path}: Fluent UI System Icons '- Version:' declares commit {declared_commit!r}, "
                        f"expected {EXPECTED_COMMIT!r}"
                    )
        if "- Licence: MIT" not in fluent_section:
            problems.append(f"{notices_path}: Fluent UI System Icons section missing SPDX Licence: MIT line")
        if EXPECTED_MIT_TEXT not in fluent_section:
            problems.append(f"{notices_path}: Fluent UI System Icons section missing full verbatim MIT licence text")

    return problems
