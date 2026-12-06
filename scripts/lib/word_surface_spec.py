# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Word Surface Chapter validator and behavioral reference models (D02 T02 §7)."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shell_layout

DEFAULT_SPEC = ROOT / "design" / "SPEC.md"
DEFAULT_SHELL_CHROME = ROOT / "design" / "inventory" / "shell" / "chrome.json"
DEFAULT_RIBBON = ROOT / "design" / "inventory" / "word" / "ribbon.json"
DEFAULT_PANES = ROOT / "design" / "inventory" / "word" / "panes.json"
DEFAULT_DIALOGS = ROOT / "design" / "inventory" / "word" / "dialogs.json"
DEFAULT_OPTIONS = ROOT / "design" / "inventory" / "word" / "options.json"
DEFAULT_STATUSBAR = ROOT / "design" / "inventory" / "word" / "statusbar.json"
DEFAULT_MOCKUP = ROOT / "design" / "mockups" / "write.svg"
DEFAULT_REVIEW_RECORD = ROOT / "docs" / "reviews" / "02-interface" / "D02-T02-s7.md"
ALLOWED_SIGNOFF_RECORDS: frozenset[str] = frozenset({
    "docs/reviews/02-interface/write-mockup-signoff.md",
    "docs/reviews/02-interface/D02-T02-s7.md",
})

REQUIRED_SHELL_REGION_IDS: tuple[str, ...] = (
    "shell.region.titlebar",
    "shell.region.tabrow",
    "shell.region.ribbon",
    "shell.region.documentArea",
    "shell.region.statusbar",
)


def load_shell_region_bounds(chrome_path: Path = DEFAULT_SHELL_CHROME) -> dict[str, tuple[int, int, int, int]]:
    """Read authoritative fhd-100 shell region bounds directly from design/inventory/shell/chrome.json."""
    records = json.loads(chrome_path.read_text(encoding="utf-8"))
    out: dict[str, tuple[int, int, int, int]] = {}
    for rec in records:
        rid = rec.get("id")
        if rid in REQUIRED_SHELL_REGION_IDS and isinstance(rec.get("bounds"), dict):
            b = rec["bounds"]
            out[rid] = (int(b["x"]), int(b["y"]), int(b["width"]), int(b["height"]))
    return out


EXPECTED_SHELL_REGIONS: dict[str, tuple[int, int, int, int]] = load_shell_region_bounds()

REQUIRED_HOME_GROUPS: tuple[str, ...] = (
    "Clipboard", "Font", "Paragraph", "Styles", "Editing",
    "Voice", "Sensitivity", "Editor", "Add-ins",
)

CONTEXTUAL_TAB_RULES: dict[str, tuple[str, ...]] = {
    "in_table": ("word.table-design", "word.table-layout"),
    "picture_selected": ("word.picture-format",),
    "shape_selected": ("word.shape-format",),
    "header_footer_active": ("word.header-footer",),
    "equation_active": ("word.equation",),
    "chart_selected": ("word.chart-design", "word.format"),
    "smartart_selected": ("word.smartart-design", "word.format-tabsmartarttoolsformat"),
    "graphic_selected": ("word.graphics-format",),
    "model3d_selected": ("word.3d-model",),
    "outline_view": ("word.outlining",),
    "print_preview_edit": ("word.print-preview",),
    "background_removal": ("word.background-removal",),
    "immersive_reader": ("word.immersive-reader",),
}


@dataclass(frozen=True)
class ViewProfile:
    name: str
    control_id: str
    canvas_mode: str
    shows_pages: bool
    shows_headers_footers: bool
    shown_regions: tuple[str, ...]
    hidden_regions: tuple[str, ...]
    contextual_tabs: tuple[str, ...]
    restores_prior_on_exit: bool


WORD_VIEWS: dict[str, ViewProfile] = {
    "print-layout": ViewProfile(
        name="Print Layout",
        control_id="word.view.views.print-layout",
        canvas_mode="paged-with-margins",
        shows_pages=True,
        shows_headers_footers=True,
        shown_regions=("titlebar", "tabrow", "ribbon", "h-ruler", "v-ruler", "documentArea", "statusbar"),
        hidden_regions=(),
        contextual_tabs=(),
        restores_prior_on_exit=False,
    ),
    "read-mode": ViewProfile(
        name="Read Mode",
        control_id="word.view.views.read-mode",
        canvas_mode="two-column-paged-reader",
        shows_pages=True,
        shows_headers_footers=False,
        shown_regions=("reading-toolbar", "documentArea", "statusbar-minimal"),
        hidden_regions=("tabrow", "ribbon", "h-ruler", "v-ruler"),
        contextual_tabs=(),
        restores_prior_on_exit=True,
    ),
    "web-layout": ViewProfile(
        name="Web Layout",
        control_id="word.view.views.web-layout",
        canvas_mode="viewport-reflow",
        shows_pages=False,
        shows_headers_footers=False,
        shown_regions=("titlebar", "tabrow", "ribbon", "h-ruler", "documentArea", "statusbar"),
        hidden_regions=("v-ruler",),
        contextual_tabs=(),
        restores_prior_on_exit=False,
    ),
    "outline": ViewProfile(
        name="Outline",
        control_id="word.view.views.outline",
        canvas_mode="hierarchical-outline",
        shows_pages=False,
        shows_headers_footers=False,
        shown_regions=("titlebar", "tabrow", "ribbon", "documentArea", "statusbar"),
        hidden_regions=("h-ruler", "v-ruler"),
        contextual_tabs=("word.outlining",),
        restores_prior_on_exit=True,
    ),
    "draft": ViewProfile(
        name="Draft",
        control_id="word.view.views.draft",
        canvas_mode="continuous-unpaged-style-area",
        shows_pages=False,
        shows_headers_footers=False,
        shown_regions=("titlebar", "tabrow", "ribbon", "h-ruler", "documentArea", "statusbar"),
        hidden_regions=("v-ruler",),
        contextual_tabs=(),
        restores_prior_on_exit=False,
    ),
    "focus": ViewProfile(
        name="Focus",
        control_id="word.view.immersive.focus",
        canvas_mode="distraction-free-fullscreen",
        shows_pages=True,
        shows_headers_footers=True,
        shown_regions=("documentArea", "top-hover-bar"),
        hidden_regions=("titlebar", "tabrow", "ribbon", "h-ruler", "v-ruler", "statusbar"),
        contextual_tabs=(),
        restores_prior_on_exit=True,
    ),
    "immersive-reader": ViewProfile(
        name="Immersive Reader",
        control_id="word.view.immersive.immersive-reader",
        canvas_mode="adjustable-column-reader",
        shows_pages=False,
        shows_headers_footers=False,
        shown_regions=("titlebar", "tabrow", "ribbon", "documentArea", "statusbar"),
        hidden_regions=("h-ruler", "v-ruler"),
        contextual_tabs=("word.immersive-reader",),
        restores_prior_on_exit=True,
    ),
}


class ContextualTabStateModel:
    """Determines which Word contextual tabs are active for a given document selection/mode context."""

    def __init__(self, **flags: bool) -> None:
        self.flags: dict[str, bool] = {k: bool(flags.get(k, False)) for k in CONTEXTUAL_TAB_RULES}

    def set_context(self, **flags: bool) -> None:
        for k, v in flags.items():
            if k not in CONTEXTUAL_TAB_RULES:
                raise KeyError(f"Unknown contextual-tab flag: {k}")
            self.flags[k] = bool(v)

    def active_contextual_tabs(self) -> tuple[str, ...]:
        active: list[str] = []
        for flag, tab_ids in CONTEXTUAL_TAB_RULES.items():
            if self.flags.get(flag):
                active.extend(tab_ids)
        return tuple(active)

    def is_tab_available(self, tab_id: str) -> bool:
        return tab_id in self.active_contextual_tabs()


class WordViewController:
    """Models Word view transitions, distinct canvas geometry, contextual tabs, and prior-view restoration."""

    def __init__(self, initial: str = "print-layout") -> None:
        if initial not in WORD_VIEWS:
            raise ValueError(f"Unknown view: {initial}")
        self.current: str = initial
        self._return_stack: list[str] = []

    def profile(self) -> ViewProfile:
        return WORD_VIEWS[self.current]

    def enter(self, view_key: str) -> ViewProfile:
        if view_key not in WORD_VIEWS:
            raise ValueError(f"Unknown view: {view_key}")
        target = WORD_VIEWS[view_key]
        if target.restores_prior_on_exit and view_key != self.current:
            self._return_stack.append(self.current)
        elif not target.restores_prior_on_exit:
            self._return_stack.clear()
        self.current = view_key
        return target

    def exit_current(self) -> ViewProfile:
        prof = WORD_VIEWS[self.current]
        if prof.restores_prior_on_exit and self._return_stack:
            self.current = self._return_stack.pop()
        return WORD_VIEWS[self.current]


def _extract_section(spec_text: str, heading: str) -> str:
    norm = spec_text.replace("\r\n", "\n").replace("\r", "\n")
    m = re.search(rf"(?m)^{re.escape(heading)}[ \t]*$", norm)
    if not m:
        return ""
    rest = norm[m.end():]
    nxt = re.search(r"\n## ", rest)
    return norm[m.start():m.end() + (nxt.start() if nxt else len(rest))]


def validate_word_ribbon_inventory(
    *,
    spec_path: Path = DEFAULT_SPEC,
    ribbon_path: Path = DEFAULT_RIBBON,
    ribbon_records: list[dict] | None = None,
) -> list[str]:
    """Validate all 27 tabs, 143 groups, 581 controls, and 7,934 menu items against ## Word and inventory integrity."""
    problems: list[str] = []
    chapter = _extract_section(spec_path.read_text(encoding="utf-8"), "## Word")
    if not chapter:
        return [f"{spec_path}: missing '## Word' chapter"]
    records = ribbon_records if ribbon_records is not None else json.loads(ribbon_path.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in records if isinstance(r, dict) and r.get("id")}

    tabs = [r for r in records if r.get("kind") in ("tab", "contextualTab")]
    groups = [r for r in records if r.get("kind") == "group"]
    controls = [r for r in records if r.get("kind") == "control"]
    menu_items = [r for r in records if r.get("kind") == "menuItem"]

    if len(tabs) != 27:
        problems.append(f"{ribbon_path}: expected 27 tabs (11 main + 16 contextual), found {len(tabs)}")
    if len(groups) != 143:
        problems.append(f"{ribbon_path}: expected 143 groups, found {len(groups)}")
    if len(controls) != 581:
        problems.append(f"{ribbon_path}: expected 581 controls, found {len(controls)}")
    if len(menu_items) != 7934:
        problems.append(f"{ribbon_path}: expected 7934 menu items, found {len(menu_items)}")

    # Verify parentage and order across every group, control, and menuItem
    for rec in groups:
        parent = by_id.get(rec.get("parent", ""))
        if not parent or parent.get("kind") not in ("tab", "contextualTab"):
            problems.append(f"{ribbon_path}: group `{rec['id']}` has invalid parent `{rec.get('parent')}`")
    for rec in controls:
        parent = by_id.get(rec.get("parent", ""))
        if not parent or parent.get("kind") not in ("group", "control"):
            problems.append(f"{ribbon_path}: control `{rec['id']}` has invalid parent `{rec.get('parent')}`")
        if not rec["id"].startswith(rec.get("parent", "") + "."):
            problems.append(f"{ribbon_path}: control `{rec['id']}` moved outside parent `{rec.get('parent')}`")
    menu_by_parent: dict[str, list[dict]] = {}
    for rec in menu_items:
        pid = rec.get("parent", "")
        parent = by_id.get(pid)
        if not parent:
            problems.append(f"{ribbon_path}: menuItem `{rec['id']}` has missing parent `{pid}`")
        else:
            if rec["id"].split(".")[:4] != pid.split(".")[:4]:
                problems.append(f"{ribbon_path}: menuItem `{rec['id']}` reassigned outside parent `{pid}`")
            menu_by_parent.setdefault(pid, []).append(rec)
    for pid, siblings in menu_by_parent.items():
        orders = [r.get("order") for r in siblings]
        if orders != list(range(len(orders))):
            problems.append(f"{ribbon_path}: menuItem sibling order mismatch under `{pid}`: {orders[:5]}")

    # Verify every tab and every group appears in ## Word in exact per-tab inventory order
    groups_by_tab: dict[str, list[dict]] = {}
    for g in groups:
        groups_by_tab.setdefault(g["parent"], []).append(g)
    for gs in groups_by_tab.values():
        gs.sort(key=lambda x: x.get("order", 0))

    for t in tabs:
        tid = t["id"]
        if f"#### `{tid}`" not in chapter:
            problems.append(f"{spec_path}: ## Word missing tab section `#### `{tid}``")
            continue
        t_pos = chapter.index(f"#### `{tid}`")
        nxt_m = re.search(r"\n###+ ", chapter[t_pos + 1:])
        tab_block = chapter[t_pos:t_pos + 1 + nxt_m.start()] if nxt_m else chapter[t_pos:]
        found_gids = re.findall(r"^\|\s*`(word\.[A-Za-z0-9._-]+)`\s*\|", tab_block, flags=re.MULTILINE)
        expected_gids = [g["id"] for g in groups_by_tab.get(tid, [])]
        if found_gids != expected_gids:
            problems.append(
                f"{spec_path}: ## Word group order mismatch for `{tid}`: got {len(found_gids)} vs expected {len(expected_gids)}"
            )

    # Verify shortcut contract preservation (Alt+Q -> search, document Ctrl+K -> hyperlink)
    if shell_layout.resolve_shortcut("Alt+Q", focus_scope="document")["owner"] != "shell.titlebar.search":
        problems.append("Shortcut invariant broken: Alt+Q must route to shell.titlebar.search")
    if shell_layout.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"] != "word.command.hyperlink":
        problems.append("Shortcut invariant broken: document Ctrl+K must route to word.command.hyperlink")

    return problems


def validate_word_panes_inventory(
    *,
    spec_path: Path = DEFAULT_SPEC,
    panes_path: Path = DEFAULT_PANES,
    panes_records: list[dict] | None = None,
) -> list[str]:
    """Validate all 8 Word panes, openers, dock sides, and every child control against ## Word and panes.json."""
    problems: list[str] = []
    chapter = _extract_section(spec_path.read_text(encoding="utf-8"), "## Word")
    if not chapter:
        return [f"{spec_path}: missing '## Word' chapter"]
    records = panes_records if panes_records is not None else json.loads(panes_path.read_text(encoding="utf-8"))
    panes_list = [r for r in records if r.get("kind") == "pane"]
    children_by_pane: dict[str, list[dict]] = {}
    for r in records:
        if r.get("parent"):
            children_by_pane.setdefault(r["parent"], []).append(r)

    if len(panes_list) != 8:
        problems.append(f"{panes_path}: expected 8 panes, found {len(panes_list)}")

    for p in panes_list:
        pid = p["id"]
        opener = p.get("openedBy") or ""
        m = re.search(rf"(?m)^- \*\*`{re.escape(pid)}`[^\n]+$", chapter)
        if not m:
            problems.append(f"{spec_path}: ## Word missing pane specification line for `{pid}`")
            continue
        line = m.group(0)
        if f"opened by `{opener}`" not in line:
            problems.append(f"{spec_path}: ## Word pane `{pid}` missing or wrong opener (expected `{opener}`)")
        for child in children_by_pane.get(pid, []):
            cid = child["id"]
            if f"`{cid}`" not in line:
                problems.append(f"{spec_path}: ## Word pane `{pid}` missing child control `{cid}`")

    return problems


def validate_word_dialogs_inventory(
    *,
    spec_path: Path = DEFAULT_SPEC,
    dialogs_path: Path = DEFAULT_DIALOGS,
    options_path: Path = DEFAULT_OPTIONS,
    dialogs_records: list[dict] | None = None,
) -> list[str]:
    """Validate all 22 dialogs, 38 dialogTabs, 472 settings, openers, bounds, and word.options against ## Word."""
    problems: list[str] = []
    chapter = _extract_section(spec_path.read_text(encoding="utf-8"), "## Word")
    if not chapter:
        return [f"{spec_path}: missing '## Word' chapter"]
    records = dialogs_records if dialogs_records is not None else json.loads(dialogs_path.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in records if isinstance(r, dict) and r.get("id")}
    dlgs = [r for r in records if r.get("kind") == "dialog"]
    dtabs = [r for r in records if r.get("kind") == "dialogTab"]
    settings = [r for r in records if r.get("kind") == "setting"]

    if len(dlgs) != 22:
        problems.append(f"{dialogs_path}: expected 22 dialogs, found {len(dlgs)}")
    if len(dtabs) != 38:
        problems.append(f"{dialogs_path}: expected 38 dialogTabs, found {len(dtabs)}")
    if len(settings) != 472:
        problems.append(f"{dialogs_path}: expected 472 dialog settings, found {len(settings)}")

    # Verify every dialogTab belongs to its dialog and every setting belongs to its dialog/dialogTab/group
    for dt in dtabs:
        parent = by_id.get(dt.get("parent", ""))
        if not parent or parent.get("kind") != "dialog" or not dt["id"].startswith(parent["id"] + "."):
            problems.append(f"{dialogs_path}: dialogTab `{dt['id']}` has invalid parent `{dt.get('parent')}`")
    for s in settings:
        parent = by_id.get(s.get("parent", ""))
        if not parent or parent.get("kind") not in ("dialog", "dialogTab", "group"):
            problems.append(f"{dialogs_path}: setting `{s['id']}` has invalid parent `{s.get('parent')}`")
        elif not s["id"].startswith(parent["id"] + "."):
            problems.append(f"{dialogs_path}: setting `{s['id']}` placed under wrong tab/parent `{parent['id']}`")

    # Verify ## Word cites every dialog with its exact per-row bounds, opener, dialogTab, and word.options
    for dlg in dlgs:
        did = dlg["id"]
        opener = dlg.get("openedBy") or ""
        b = dlg.get("bounds") or {}
        dsize = f"`{int(b.get('width', 0))}x{int(b.get('height', 0))}`"
        if f"| `{did}` | {dsize} |" not in chapter:
            problems.append(f"{spec_path}: ## Word missing or mismatched dialog row `| `{did}` | {dsize} |`")
        if f"`{did}` (opened by `{opener}`)" not in chapter:
            problems.append(f"{spec_path}: ## Word missing or wrong opener binding `{opener}` for `{did}`")
    for dt in dtabs:
        if f"`{dt['id']}`" not in chapter:
            problems.append(f"{spec_path}: ## Word missing dialogTab citation `{dt['id']}`")

    if "`word.options`" not in chapter or not options_path.is_file():
        problems.append(f"{spec_path}: ## Word must cite `word.options` backed by `{options_path}`")

    return problems


def _has_visible_drawable(elem: ET.Element) -> bool:
    """True when an SVG group contains at least one visible drawable primitive or non-empty text."""
    for child in elem.iter():
        if child is elem:
            continue
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "text" and "".join(child.itertext()).strip():
            return True
        if tag == "rect":
            if float(child.attrib.get("width", 0)) > 0 and float(child.attrib.get("height", 0)) > 0:
                if child.attrib.get("fill", "black") != "none" or child.attrib.get("stroke", "none") != "none":
                    return True
        if tag in ("path", "line", "circle", "ellipse", "polygon", "polyline"):
            return True
    return False


def _read_mockup_region_rects(mockup_path: Path) -> dict[str, tuple[int, int, int, int]]:
    root = ET.fromstring(mockup_path.read_text(encoding="utf-8"))
    out: dict[str, tuple[int, int, int, int]] = {}
    for elem in root.iter():
        inv = elem.attrib.get("data-inventory-id")
        if inv in REQUIRED_SHELL_REGION_IDS:
            rect = next((c for c in elem if c.tag.endswith("rect")), None)
            if rect is not None:
                out[inv] = (
                    int(float(rect.attrib.get("x", -999))),
                    int(float(rect.attrib.get("y", -999))),
                    int(float(rect.attrib.get("width", -999))),
                    int(float(rect.attrib.get("height", -999))),
                )
    return out


def validate_write_mockup(
    *,
    mockup_path: Path = DEFAULT_MOCKUP,
    statusbar_path: Path = DEFAULT_STATUSBAR,
    chrome_path: Path = DEFAULT_SHELL_CHROME,
) -> list[str]:
    """Validate design/mockups/write.svg geometry (<= 1 px vs Shell fhd-100) AND non-empty visible UI elements."""
    problems: list[str] = []
    if not mockup_path.is_file():
        return [f"{mockup_path}: missing Write mockup SVG"]
    root = ET.fromstring(mockup_path.read_text(encoding="utf-8"))
    if root.attrib.get("viewBox") != "0 0 1920 1080":
        problems.append(f"{mockup_path}: viewBox must be '0 0 1920 1080', got {root.attrib.get('viewBox')!r}")

    shell_bounds = load_shell_region_bounds(chrome_path)
    by_inv: dict[str, ET.Element] = {}
    by_id: dict[str, ET.Element] = {}
    groups_by_label: dict[str, ET.Element] = {}
    for elem in root.iter():
        inv = elem.attrib.get("data-inventory-id")
        if inv:
            by_inv[inv] = elem
        eid = elem.attrib.get("id")
        if eid:
            by_id[eid] = elem
        glbl = elem.attrib.get("data-group-label")
        if glbl:
            groups_by_label[glbl] = elem

    for reg_id, (ex, ey, ew, eh) in shell_bounds.items():
        elem = by_inv.get(reg_id)
        if elem is None:
            problems.append(f"{mockup_path}: missing shell region `{reg_id}`")
            continue
        rect = next((c for c in elem if c.tag.endswith("rect")), None)
        if rect is None:
            problems.append(f"{mockup_path}: region `{reg_id}` has no bounding <rect>")
            continue
        ax = int(float(rect.attrib.get("x", -999)))
        ay = int(float(rect.attrib.get("y", -999)))
        aw = int(float(rect.attrib.get("width", -999)))
        ah = int(float(rect.attrib.get("height", -999)))
        if max(abs(ax - ex), abs(ay - ey), abs(aw - ew), abs(ah - eh)) > 1:
            problems.append(
                f"{mockup_path}: region `{reg_id}` rect {(ax, ay, aw, ah)} differs >1 px from Shell {(ex, ey, ew, eh)}"
            )

    # 2. Verify non-empty drawable content in all 9 Home groups, both rulers, clipped 816x1056 Letter page, and 16 status items
    for glbl in REQUIRED_HOME_GROUPS:
        grp_el = groups_by_label.get(glbl)
        if grp_el is None or not _has_visible_drawable(grp_el):
            problems.append(f"{mockup_path}: missing or empty visible Home ribbon group {glbl!r}")

    for req_id in ("canvas-ruler-horizontal", "canvas-ruler-vertical", "canvas-letter-page"):
        el = by_id.get(req_id)
        if el is None or not _has_visible_drawable(el):
            problems.append(f"{mockup_path}: missing or empty visible canvas element `{req_id}`")

    page_el = by_id.get("canvas-letter-page")
    if page_el is not None:
        if not page_el.attrib.get("clip-path", "").startswith("url(#"):
            problems.append(f"{mockup_path}: canvas-letter-page must clip 816x1056 Letter sheet to document viewport")
        has_letter_rect = any(
            c.tag.endswith("rect") and int(float(c.attrib.get("width", 0))) == 816 and int(float(c.attrib.get("height", 0))) == 1056
            for c in page_el
        )
        if not has_letter_rect:
            problems.append(f"{mockup_path}: canvas-letter-page must draw full 816x1056 px Letter sheet")
        page_texts = ["".join(t.itertext()).strip() for t in page_el.iter() if t.tag.endswith("text")]
        if len([t for t in page_texts if t]) < 3:
            problems.append(f"{mockup_path}: Letter page must render visible sample text lines")

    sb_records = json.loads(statusbar_path.read_text(encoding="utf-8"))
    import word_statusbar as _wsb
    ticked_menu = {r["label"]: bool(r.get("checked")) for r in sb_records if r.get("kind") == "menuItem"}
    visible_keys = set(_wsb.expected(ticked_menu))
    expected_sb_ids = [
        r["id"] for r in sb_records
        if r.get("kind") == "statusItem"
        and (r.get("label"), str(r.get("parent", "")).rsplit(".", 1)[-1], r.get("controlType")) in visible_keys
    ]
    for sid in expected_sb_ids:
        sb_el = by_inv.get(sid)
        if sb_el is None or not _has_visible_drawable(sb_el):
            problems.append(f"{mockup_path}: missing or empty visible status bar item `{sid}`")

    return problems


def validate_mockup_review(
    *,
    spec_path: Path = DEFAULT_SPEC,
    mockup_path: Path = DEFAULT_MOCKUP,
    chrome_path: Path = DEFAULT_SHELL_CHROME,
) -> list[str]:
    """Validate ## Mockup review against actual write.svg rects, chrome.json fhd-100 capture bounds, and |delta| <= 2."""
    problems: list[str] = []
    section = _extract_section(spec_path.read_text(encoding="utf-8"), "## Mockup review")
    if not section:
        return [f"{spec_path}: missing '## Mockup review' section"]
    mockup_rects: dict[str, tuple[int, int, int, int]] = {}
    if mockup_path.is_file():
        actual_sha = _svg_sha256(mockup_path.read_bytes())
        if actual_sha not in section:
            problems.append(f"{spec_path}: ## Mockup review missing current write.svg SHA-256 `{actual_sha}`")
        mockup_rects = _read_mockup_region_rects(mockup_path)
    capture_bounds = load_shell_region_bounds(chrome_path)

    row_re = re.compile(
        r"^\|\s*Write\s*\|\s*`(shell\.region\.[A-Za-z]+)`\s*\|\s*`(\d+),\s*(\d+),\s*(\d+),\s*(\d+)`\s*\|\s*"
        r"`(\d+),\s*(\d+),\s*(\d+),\s*(\d+)`\s*\|\s*`(-?\d+)\s*px`\s*\|$",
        flags=re.MULTILINE,
    )
    seen_regions: set[str] = set()
    for m in row_re.finditer(section):
        reg = m.group(1)
        seen_regions.add(reg)
        mtup = tuple(int(m.group(i)) for i in range(2, 6))
        ctup = tuple(int(m.group(i)) for i in range(6, 10))
        recorded_delta = int(m.group(10))
        if reg in mockup_rects and mtup != mockup_rects[reg]:
            problems.append(
                f"{spec_path}: ## Mockup review `{reg}` mockup coords {mtup} != write.svg {mockup_rects[reg]}"
            )
        if reg in capture_bounds and ctup != capture_bounds[reg]:
            problems.append(
                f"{spec_path}: ## Mockup review `{reg}` capture coords {ctup} != chrome.json {capture_bounds[reg]}"
            )
        actual_max = max(abs(a - b) for a, b in zip(mtup, ctup))
        if recorded_delta < 0 or recorded_delta != actual_max:
            problems.append(
                f"{spec_path}: ## Mockup review `{reg}` recorded delta {recorded_delta} != abs max {actual_max}"
            )
        if actual_max > 2:
            problems.append(
                f"{spec_path}: ## Mockup review `{reg}` edge delta {actual_max} px exceeds 2 px limit"
            )

    for reg in REQUIRED_SHELL_REGION_IDS:
        if reg not in seen_regions:
            problems.append(f"{spec_path}: ## Mockup review missing Write row for `{reg}`")

    return problems


def _latest_round_body(rec_text: str) -> str:
    """Return the text of the latest ## Round N review pass only (never earlier rounds, Plan, Completion, or Reconciliation)."""
    norm = rec_text.replace("\r\n", "\n").replace("\r", "\n")
    headings = list(re.finditer(r"(?m)^## Round \d+\b", norm))
    if not headings:
        return ""
    last = headings[-1]
    rest = norm[last.end():]
    nxt = re.search(r"\n## ", rest)
    return norm[last.start():last.end() + (nxt.start() if nxt else len(rest))]


def _latest_round_verdict(rec_text: str) -> str:
    """Return the verdict line of the latest ## Round N review pass (never Plan, Completion, or Reconciliation)."""
    body = _latest_round_body(rec_text)
    if not body:
        return ""
    verdict_m = re.search(r"(?m)^OVERALL:\s*(\S+)", body)
    return verdict_m.group(0) if verdict_m else ""


def _svg_sha256(data: bytes) -> str:
    """Compute line-ending-normalized SHA-256 so LF and Windows CRLF checkouts of SVG text hash identically."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()


def _candidate_svg_sha12(candidate: str, mockup_rel: str = "design/mockups/write.svg") -> str | None:
    """Return the 12-char SHA-256 prefix of mockup_rel at git commit candidate, or None if unavailable."""
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{candidate}:{mockup_rel}"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    return _svg_sha256(proc.stdout)[:12]


def validate_signoff(
    *,
    spec_path: Path = DEFAULT_SPEC,
    mockup_path: Path = DEFAULT_MOCKUP,
    review_record_path: Path | None = None,
    require_approved: bool = True,
) -> list[str]:
    """Validate ## Sign-off Write row against write.svg SHA-256 and the exact review record path named in the row."""
    problems: list[str] = []
    section = _extract_section(spec_path.read_text(encoding="utf-8"), "## Sign-off")
    if not section:
        return [f"{spec_path}: missing '## Sign-off' section"]
    if "owner audits" not in section.lower():
        problems.append(f"{spec_path}: ## Sign-off must note that the owner audits the signed-off mockups later")

    m = re.search(
        r"^\|\s*Write\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*`([0-9a-f]{12})`\s*\|\s*`([^`]+)`\s*\|$",
        section,
        flags=re.MULTILINE,
    )
    if not m:
        return [f"{spec_path}: ## Sign-off missing well-formed Write row"]
    date_s, reviewer_s, verdict_s, sha12, rec_rel = (g.strip() for g in m.groups())
    if mockup_path.is_file():
        actual_sha12 = _svg_sha256(mockup_path.read_bytes())[:12]
        if sha12 != actual_sha12:
            problems.append(
                f"{spec_path}: ## Sign-off Write SVG SHA-256 `{sha12}` does not match current `{actual_sha12}` (superseded SVG)"
            )
    if require_approved:
        if date_s.lower() == "pending" or reviewer_s.lower().startswith("pending") or verdict_s.lower() != "approve":
            problems.append(
                f"{spec_path}: ## Sign-off Write row must record an approved independent review verdict (got {verdict_s!r})"
            )
        if review_record_path is None and rec_rel not in ALLOWED_SIGNOFF_RECORDS:
            problems.append(
                f"{spec_path}: ## Sign-off review record `{rec_rel}` is not an authorized Write sign-off record "
                f"({', '.join(sorted(ALLOWED_SIGNOFF_RECORDS))})"
            )
            return problems
        rec_path = review_record_path if review_record_path is not None else (ROOT / rec_rel)
        if not rec_path.is_file():
            problems.append(f"{spec_path}: ## Sign-off review record `{rec_rel}` does not exist")
        else:
            rec_text = rec_path.read_text(encoding="utf-8")
            latest_body = _latest_round_body(rec_text)
            latest_verdict = _latest_round_verdict(rec_text)
            if latest_verdict != "OVERALL: approve":
                problems.append(
                    f"{spec_path}: ## Sign-off review record `{rec_rel}` latest Round verdict is {latest_verdict!r} (cannot sign off)"
                )
            else:
                has_subject = bool(
                    re.search(r"\b(?:write\.svg|write mockup|d02\s+t02\s+§7)\b", latest_body, flags=re.IGNORECASE)
                )
                if not has_subject:
                    problems.append(
                        f"{spec_path}: ## Sign-off review record `{rec_rel}` latest Round does not identify the Write mockup (`write.svg`)"
                    )
                cand_m = re.search(r"(?m)^- Candidate:\s*([0-9a-f]{40})\b", latest_body)
                if cand_m:
                    cand_sha12 = _candidate_svg_sha12(cand_m.group(1))
                    if cand_sha12 != sha12:
                        problems.append(
                            f"{spec_path}: ## Sign-off review record `{rec_rel}` latest Round candidate "
                            f"`{cand_m.group(1)[:12]}` holds write.svg `{cand_sha12}` != `{sha12}`"
                        )
                elif sha12 not in latest_body:
                    problems.append(
                        f"{spec_path}: ## Sign-off review record `{rec_rel}` latest Round does not bind digest `{sha12}`"
                    )
    return problems


def validate_word_surface_spec(
    *,
    spec_path: Path = DEFAULT_SPEC,
    ribbon_path: Path = DEFAULT_RIBBON,
    panes_path: Path = DEFAULT_PANES,
    dialogs_path: Path = DEFAULT_DIALOGS,
    options_path: Path = DEFAULT_OPTIONS,
    statusbar_path: Path = DEFAULT_STATUSBAR,
    mockup_path: Path = DEFAULT_MOCKUP,
    review_record_path: Path | None = None,
    require_approved_signoff: bool = True,
) -> list[str]:
    problems: list[str] = []
    problems.extend(validate_word_ribbon_inventory(spec_path=spec_path, ribbon_path=ribbon_path))
    problems.extend(validate_word_panes_inventory(spec_path=spec_path, panes_path=panes_path))
    problems.extend(
        validate_word_dialogs_inventory(spec_path=spec_path, dialogs_path=dialogs_path, options_path=options_path)
    )
    problems.extend(validate_write_mockup(mockup_path=mockup_path, statusbar_path=statusbar_path))
    problems.extend(validate_mockup_review(spec_path=spec_path, mockup_path=mockup_path))
    problems.extend(
        validate_signoff(
            spec_path=spec_path,
            mockup_path=mockup_path,
            review_record_path=review_record_path,
            require_approved=require_approved_signoff,
        )
    )
    return problems
