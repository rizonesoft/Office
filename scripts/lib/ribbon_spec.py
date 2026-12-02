# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Ribbon Component Chapter validator and behavioral reference models (D02 T02 §4)."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shell_layout

DEFAULT_SPEC = ROOT / "design" / "SPEC.md"
DEFAULT_SCHEMA = ROOT / "design" / "inventory" / "schema.json"
DEFAULT_TOKENS = ROOT / "design" / "tokens" / "tokens.json"
DEFAULT_WORD_RIBBON = ROOT / "design" / "inventory" / "word" / "ribbon.json"
DEFAULT_SHELL_CHROME = ROOT / "design" / "inventory" / "shell" / "chrome.json"
DEFAULT_WORD_DIALOGS = ROOT / "design" / "inventory" / "word" / "dialogs.json"
DEFAULT_WORD_PANES = ROOT / "design" / "inventory" / "word" / "panes.json"
DEFAULT_MEASUREMENTS = ROOT / "design" / "spec" / "ribbon-scaling-measurements.json"

REQUIRED_STATES = ("rest", "hover", "pressed", "checked", "disabled", "focus")
REQUIRED_SIZES = ("large", "medium", "small")
PRIMARY_ROW_BUDGET = 12  # max primary command slots on a single-row 40 px Simplified Ribbon

# Known Word ribbon dialogLauncher -> target dialog or pane ID in design/inventory/word/{dialogs,panes}.json.
DIALOG_LAUNCHER_TARGETS: dict[str, str] = {
    "word.home.clipboard.office-clipboard": "word.panes.clipboard",
    "word.home.font.font-fontdialog": "word.dialogs.font",
    "word.home.paragraph.paragraph": "word.dialogs.paragraph",
    "word.home.styles.styles-stylespane": "word.panes.styles",
    "word.layout.page-setup.page-setup": "word.dialogs.page-setup",
    "word.layout.paragraph.paragraph": "word.dialogs.paragraph",
    "word.references.footnotes.footnote-and-endnote": "word.dialogs.footnote-and-endnote",
    "word.review.tracking.track-changes-options": "word.dialogs.track-changes-options",
}

# Contextual tab sets in Word (all 16 contextualTab records in design/inventory/word/ribbon.json).
WORD_CONTEXTUAL_SETS: tuple[dict[str, object], ...] = (
    {"set": "Table Tools", "trigger": "table-selection", "bandToken": "color.palette.app.write.accent",
     "tabs": ("word.table-design", "word.table-layout")},
    {"set": "Picture Tools", "trigger": "picture-selection", "bandToken": "color.palette.app.stage.accent",
     "tabs": ("word.picture-format",)},
    {"set": "Drawing Tools", "trigger": "shape-selection", "bandToken": "color.palette.app.flow.accent",
     "tabs": ("word.shape-format",)},
    {"set": "Header & Footer Tools", "trigger": "header-footer-edit", "bandToken": "color.palette.app.grid.accent",
     "tabs": ("word.header-footer",)},
    {"set": "Equation Tools", "trigger": "equation-selection", "bandToken": "color.palette.app.write.accent",
     "tabs": ("word.equation",)},
    {"set": "Chart Tools", "trigger": "chart-selection", "bandToken": "color.palette.app.plan.accent",
     "tabs": ("word.chart-design", "word.format")},
    {"set": "SmartArt Tools", "trigger": "smartart-selection", "bandToken": "color.palette.app.flow.accent",
     "tabs": ("word.smartart-design", "word.format-tabsmartarttoolsformat")},
    {"set": "Graphics Tools", "trigger": "svg-graphic-selection", "bandToken": "color.palette.app.stage.accent",
     "tabs": ("word.graphics-format",)},
    {"set": "3D Model Tools", "trigger": "3d-model-selection", "bandToken": "color.palette.app.mail.accent",
     "tabs": ("word.3d-model",)},
    {"set": "Outlining", "trigger": "outline-view", "bandToken": "color.palette.app.write.accent",
     "tabs": ("word.outlining",)},
    {"set": "Print Preview", "trigger": "print-preview-mode", "bandToken": "color.palette.app.write.accent",
     "tabs": ("word.print-preview",)},
    {"set": "Background Removal", "trigger": "background-removal-mode", "bandToken": "color.palette.app.stage.accent",
     "tabs": ("word.background-removal",)},
    {"set": "Immersive Reader", "trigger": "immersive-reader-mode", "bandToken": "color.palette.app.grid.accent",
     "tabs": ("word.immersive-reader",)},
)


# ---------------------------------------------------------------------------
# 1. General ribbon scaling algorithm (non-lookup priority-based greedy solver)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScaleStep:
    """One width-reducing transition for a ribbon group."""

    from_state: str
    to_state: str
    to_width: int
    priority: int  # lower number triggers first


@dataclass(frozen=True)
class GroupScaleSpec:
    """Declarative scaling policy for one ribbon group."""

    group_id: str
    label: str
    large_width: int
    steps: tuple[ScaleStep, ...] = ()
    control_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlacedGroup:
    group_id: str
    label: str
    state: str
    x: int
    width: int
    overflowed: bool
    keyboard_route: str


@dataclass(frozen=True)
class RibbonLayoutResult:
    client_width: int
    available_width: int
    visible_groups: tuple[PlacedGroup, ...]
    overflow_groups: tuple[PlacedGroup, ...]
    has_overflow_chevron: bool
    total_visible_width: int

    def states_by_label(self) -> dict[str, str]:
        out = {g.label: g.state for g in self.visible_groups}
        for g in self.overflow_groups:
            out[g.label] = "overflow"
        return out


def ribbon_available_width(client_width: int) -> int:
    """Usable horizontal budget for ribbon groups at client_width (15% chrome reserve capped at 180 px, min 36 px)."""
    reserve = max(36, min(180, int(client_width * 0.15)))
    return max(0, client_width - reserve)


def solve_ribbon_layout(
    groups: tuple[GroupScaleSpec, ...],
    client_width: int,
    *,
    left_margin: int = 12,
    overflow_chevron_width: int = 24,
) -> RibbonLayoutResult:
    """Pure priority-based greedy scaling solver (no lookup table).

    1. Start every group at its widest ('large') variant.
    2. While total width exceeds available_width, apply the lowest-priority-number remaining
       width-reducing transition across all groups.
    3. If no width-reducing transition remains and total width still exceeds available_width,
       move rightmost groups into the overflow strip (reserving overflow_chevron_width) until
       the remaining visible groups fit with zero clipping, giving every overflowed group an
       explicit keyboard route via the overflow chevron and KeyTips.
    """
    available = ribbon_available_width(client_width)
    states = [
        {"spec": g, "state": "large", "width": g.large_width, "step_idx": 0}
        for g in groups
    ]

    while sum(item["width"] for item in states) > available:
        best_idx = None
        best_key = None
        for idx, item in enumerate(states):
            steps = item["spec"].steps
            si = item["step_idx"]
            if si >= len(steps):
                continue
            step = steps[si]
            if step.from_state != item["state"] or step.to_width >= item["width"]:
                continue
            key = (step.priority, -idx)  # ties break right-to-left
            if best_key is None or key < best_key:
                best_key = key
                best_idx = idx
        if best_idx is None:
            break
        chosen = states[best_idx]
        step = chosen["spec"].steps[chosen["step_idx"]]
        chosen["state"] = step.to_state
        chosen["width"] = step.to_width
        chosen["step_idx"] += 1

    # Overflow rightmost groups if even all-collapsed widths exceed available budget.
    visible_items = list(states)
    overflow_items: list[dict] = []
    if sum(item["width"] for item in visible_items) > available:
        budget_with_chevron = max(0, available - overflow_chevron_width)
        while visible_items and sum(item["width"] for item in visible_items) > budget_with_chevron:
            overflow_items.insert(0, visible_items.pop())

    placed_visible: list[PlacedGroup] = []
    x = left_margin
    for item in visible_items:
        spec = item["spec"]
        route = f"RibbonTab -> Group({spec.label})"
        if item["state"] == "collapsed":
            route = f"RibbonTab -> CollapsedGroupButton({spec.label}) -> Enter/DownArrow"
        placed_visible.append(PlacedGroup(
            group_id=spec.group_id,
            label=spec.label,
            state=item["state"],
            x=x,
            width=item["width"],
            overflowed=False,
            keyboard_route=route,
        ))
        x += item["width"]

    placed_overflow: list[PlacedGroup] = []
    for item in overflow_items:
        spec = item["spec"]
        placed_overflow.append(PlacedGroup(
            group_id=spec.group_id,
            label=spec.label,
            state="overflow",
            x=-1,
            width=item["width"],
            overflowed=True,
            keyboard_route=f"RibbonTab -> OverflowChevron(Alt+Right) -> Menu({spec.label})",
        ))

    return RibbonLayoutResult(
        client_width=client_width,
        available_width=available,
        visible_groups=tuple(placed_visible),
        overflow_groups=tuple(placed_overflow),
        has_overflow_chevron=bool(placed_overflow),
        total_visible_width=sum(g.width for g in placed_visible),
    )


# Role-based scale policies derived from live Word Home measurements (16.0.20625.20142):
# Priority tiers:
#   10: In-ribbon galleries collapse to dropdown button first (Styles)
#   20: Secondary multi-control groups collapse right-to-left (Editing; Insert: Text, Symbols, Links, Pages)
#   30: Core editing/content multi-control groups compress to medium (Font, Paragraph; Insert: Illustrations, Header & Footer)
#   40: Core editing multi-control groups collapse to dropdown (Font, Paragraph)
#   50: Add-in / third-party multi-control groups collapse (Adobe Acrobat)
#   Single-control groups (Clipboard-style fixed compact or 1-control groups) have no width-reducing step and overflow last.
WORD_HOME_SCALE_SPECS: tuple[GroupScaleSpec, ...] = (
    GroupScaleSpec("word.home.clipboard", "Clipboard", 84),
    GroupScaleSpec("word.home.font", "Font", 312, (
        ScaleStep("large", "medium", 235, 30),
        ScaleStep("medium", "collapsed", 55, 40),
    )),
    GroupScaleSpec("word.home.paragraph", "Paragraph", 251, (
        ScaleStep("large", "medium", 193, 30),
        ScaleStep("medium", "collapsed", 71, 40),
    )),
    GroupScaleSpec("word.home.styles", "Styles", 479, (
        ScaleStep("large", "collapsed", 58, 10),
    )),
    GroupScaleSpec("word.home.editing", "Editing", 95, (
        ScaleStep("large", "collapsed", 55, 20),
    )),
    GroupScaleSpec("word.home.adobe-acrobat", "Adobe Acrobat", 254, (
        ScaleStep("large", "collapsed", 70, 50),
    )),
    GroupScaleSpec("word.home.voice", "Voice", 58),
    GroupScaleSpec("word.home.sensitivity", "Sensitivity", 73),
    GroupScaleSpec("word.home.add-ins", "Add-ins", 62),
    GroupScaleSpec("word.home.assistance", "Assistance", 58),
)

WORD_INSERT_SCALE_SPECS: tuple[GroupScaleSpec, ...] = (
    GroupScaleSpec("word.insert.pages", "Pages", 146, (
        ScaleStep("large", "collapsed", 55, 20),
    )),
    GroupScaleSpec("word.insert.tables", "Tables", 58),
    GroupScaleSpec("word.insert.illustrations", "Illustrations", 367, (
        ScaleStep("large", "medium", 218, 30),
        ScaleStep("medium", "collapsed", 64, 40),
    )),
    GroupScaleSpec("word.insert.media", "Media", 58),
    GroupScaleSpec("word.insert.links", "Links", 173, (
        ScaleStep("large", "collapsed", 55, 20),
    )),
    GroupScaleSpec("word.insert.comments", "Comments", 74),
    GroupScaleSpec("word.insert.header-footer", "Header & Footer", 163, (
        ScaleStep("large", "medium", 132, 30),
        ScaleStep("medium", "collapsed", 64, 40),
    )),
    GroupScaleSpec("word.insert.text", "Text", 330, (
        ScaleStep("large", "collapsed", 55, 20),
    )),
    GroupScaleSpec("word.insert.symbols", "Symbols", 113, (
        ScaleStep("large", "collapsed", 62, 20),
    )),
    GroupScaleSpec("word.insert.esignature", "eSignature", 76),
)

# Documented intentional improvement over Word 16.0.20625.20142: at 800 px Word switches the single-control
# Assistance button from 42x76 vertical large to 63x24 horizontal medium, widening the group from 58 px to 79 px.
# Rizonesoft Office forbids width-increasing scale steps and keeps Assistance at 58 px (saving 21 px).
DOCUMENTED_WIDTH_IMPROVEMENTS: dict[tuple[str, int, str], tuple[int, int]] = {
    ("Home", 800, "Assistance"): (58, 79),  # (solver_width_px, word_measured_width_px)
}


# ---------------------------------------------------------------------------
# 2. Control interaction, Gallery live preview, Contextual tabs, KeyTips
# ---------------------------------------------------------------------------

@dataclass
class SplitButtonModel:
    control_id: str
    command_id: str
    menu_items: tuple[str, ...]
    menu_open: bool = False
    focus_target: str = "document"
    invocations: list[str] = field(default_factory=list)

    def click_primary(self) -> bool:
        self.menu_open = False
        self.invocations.append(self.command_id)
        return True

    def click_dropdown_arrow(self) -> bool:
        self.menu_open = not self.menu_open
        self.focus_target = f"{self.control_id}.menu" if self.menu_open else self.control_id
        return self.menu_open

    def press_escape(self) -> None:
        self.menu_open = False
        self.focus_target = self.control_id


@dataclass
class DialogLauncherModel:
    launcher_id: str
    target_dialog_id: str
    dialog_open: bool = False
    focus_target: str = ""

    def activate(self) -> str:
        self.dialog_open = True
        self.focus_target = self.target_dialog_id
        return self.target_dialog_id

    def dismiss(self) -> str:
        self.dialog_open = False
        self.focus_target = self.launcher_id
        return self.focus_target


@dataclass
class GalleryModel:
    """In-ribbon gallery (e.g. word.home.styles.styles) with live hover preview, Escape rollback, and commit."""

    gallery_id: str
    items: tuple[str, ...]
    committed_style: str
    selection_range: tuple[int, int] = (0, 12)
    preview_style: str | None = None
    focused_index: int = 0
    expanded: bool = False
    focus_target: str = "document"
    undo_units: list[tuple[str, str, str]] = field(default_factory=list)  # (op, old_style, new_style)

    @property
    def rendered_style(self) -> str:
        return self.preview_style if self.preview_style is not None else self.committed_style

    def open_dropdown(self) -> None:
        self.expanded = True
        self.focus_target = f"{self.gallery_id}.popup"

    def hover_item(self, item_id: str) -> None:
        if item_id not in self.items:
            raise ValueError(f"Unknown gallery item: {item_id}")
        self.preview_style = item_id

    def move_keyboard(self, delta: int) -> str:
        self.focused_index = max(0, min(len(self.items) - 1, self.focused_index + delta))
        item = self.items[self.focused_index]
        self.preview_style = item
        self.focus_target = item
        return item

    def press_escape(self) -> None:
        self.preview_style = None
        self.expanded = False
        self.focus_target = "document"

    def commit_focused(self) -> bool:
        chosen = self.items[self.focused_index]
        old = self.committed_style
        self.preview_style = None
        self.expanded = False
        self.focus_target = "document"
        if chosen == old:
            return False
        self.committed_style = chosen
        self.undo_units.append(("apply-style", old, chosen))
        return True


@dataclass
class ContextualTabModel:
    """Manages contextual tab set activation on selection and focus/tab restoration on context loss."""

    active_tab: str = "word.home"
    last_non_contextual_tab: str = "word.home"
    active_sets: list[str] = field(default_factory=list)
    focus_target: str = "document"

    def select_tab(self, tab_id: str) -> None:
        contextual_ids = {t for s in WORD_CONTEXTUAL_SETS for t in s["tabs"]}
        if tab_id not in contextual_ids:
            self.last_non_contextual_tab = tab_id
        self.active_tab = tab_id

    def update_selection_context(self, trigger: str | None) -> tuple[str, ...]:
        matched = [s for s in WORD_CONTEXTUAL_SETS if s["trigger"] == trigger]
        if matched:
            self.active_sets = [str(s["set"]) for s in matched]
            tabs = tuple(t for s in matched for t in s["tabs"])
            return tabs
        # Selection lost its context: remove contextual tabs, return to last non-contextual tab, keep document focus.
        contextual_ids = {t for s in WORD_CONTEXTUAL_SETS for t in s["tabs"]}
        self.active_sets = []
        if self.active_tab in contextual_ids:
            self.active_tab = self.last_non_contextual_tab or "word.home"
        self.focus_target = "document"
        return ()


@dataclass
class KeyTipModel:
    """Alt KeyTips state machine supporting multi-character prefixes, Escape step-back, collapsed groups, and overflow."""

    root_map: dict[str, str]
    tab_maps: dict[str, dict[str, str]]
    collapsed_group_maps: dict[str, dict[str, str]] = field(default_factory=dict)
    overflow_map: dict[str, str] = field(default_factory=dict)
    layer: str = "inactive"  # inactive | root | tab | collapsed-group | overflow
    active_tab: str | None = None
    active_container: str | None = None
    buffer: str = ""
    focus_target: str = "document"
    invoked: list[str] = field(default_factory=list)
    refusals: int = 0

    def press_alt(self) -> None:
        self.layer = "root"
        self.active_tab = None
        self.active_container = None
        self.buffer = ""
        self.focus_target = "shell.keytips.layer"

    def press_key(self, char: str) -> str:
        if self.layer == "inactive":
            return "ignored"
        cand = (self.buffer + char.upper()).strip()
        active_map = self._current_map()
        if cand in active_map:
            target = active_map[cand]
            self.buffer = ""
            if self.layer == "root" and target in self.tab_maps:
                self.layer = "tab"
                self.active_tab = target
                self.focus_target = target
                return f"enter-tab:{target}"
            if self.layer == "tab" and target in self.collapsed_group_maps:
                self.layer = "collapsed-group"
                self.active_container = target
                self.focus_target = target
                return f"open-collapsed:{target}"
            if self.layer == "tab" and target == "ribbon.overflow":
                self.layer = "overflow"
                self.active_container = "ribbon.overflow"
                self.focus_target = "ribbon.overflow"
                return "open-overflow"
            self.invoked.append(target)
            self.layer = "inactive"
            self.active_tab = None
            self.active_container = None
            self.focus_target = "document"
            return f"invoke:{target}"
        if any(k.startswith(cand) for k in active_map):
            self.buffer = cand
            return f"prefix:{cand}"
        self.refusals += 1
        return "invalid"

    def press_escape(self) -> str:
        if self.buffer:
            self.buffer = ""
            return f"clear-prefix:{self.layer}"
        if self.layer in ("collapsed-group", "overflow"):
            self.layer = "tab"
            self.active_container = None
            self.focus_target = self.active_tab or "shell.keytips.layer"
            return "back-to-tab"
        if self.layer == "tab":
            self.layer = "root"
            self.active_tab = None
            self.focus_target = "shell.keytips.layer"
            return "back-to-root"
        self.layer = "inactive"
        self.focus_target = "document"
        return "dismissed"

    def _current_map(self) -> dict[str, str]:
        if self.layer == "root":
            return self.root_map
        if self.layer == "tab" and self.active_tab:
            return self.tab_maps.get(self.active_tab, {})
        if self.layer == "collapsed-group" and self.active_container:
            return self.collapsed_group_maps.get(self.active_container, {})
        if self.layer == "overflow":
            return self.overflow_map
        return {}


# ---------------------------------------------------------------------------
# 3. Simplified Ribbon derivation and persistence
# ---------------------------------------------------------------------------

def derive_simplified_tab(
    tab_id: str,
    ribbon_records: list[dict],
    *,
    primary_budget: int = PRIMARY_ROW_BUDGET,
) -> dict[str, object]:
    """Deterministically partition every applicable control on tab_id into primary + overflow in inventory order."""
    by_parent: dict[str, list[dict]] = {}
    for rec in ribbon_records:
        p = rec.get("parent")
        if p:
            by_parent.setdefault(p, []).append(rec)
    groups = [
        g for g in sorted(by_parent.get(tab_id, []), key=lambda x: x.get("order", 0))
        if g.get("kind") == "group" and g.get("disposition", "build") != "excluded"
    ]
    ordered_controls: list[dict] = []
    first_per_group: list[str] = []
    for g in groups:
        g_ctrls = [
            c for c in sorted(by_parent.get(g["id"], []), key=lambda x: x.get("order", 0))
            if c.get("kind") == "control" and c.get("disposition", "build") != "excluded"
        ]
        if g_ctrls:
            first_per_group.append(g_ctrls[0]["id"])
        ordered_controls.extend(g_ctrls)

    selected_ids: set[str] = set()
    for cid in first_per_group:
        if len(selected_ids) < primary_budget:
            selected_ids.add(cid)
    for c in ordered_controls:
        if len(selected_ids) >= primary_budget:
            break
        selected_ids.add(c["id"])

    primary = [c["id"] for c in ordered_controls if c["id"] in selected_ids]
    overflow = [c["id"] for c in ordered_controls if c["id"] not in selected_ids]
    return {
        "tabId": tab_id,
        "primary": primary,
        "overflow": overflow,
        "allOrdered": [c["id"] for c in ordered_controls],
    }


def _atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON atomically via a unique temporary file in path.parent so concurrent saves never collide."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, indent=2) + "\n")
            fh.flush()
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


@dataclass
class RibbonLayoutPreferences:
    """Persists Classic vs Simplified layout per app without altering ribbon_mode or qat_visible (D03 T01 §13)."""

    app_id: str
    ribbon_layout: str = "classic"  # classic | simplified
    ribbon_mode: str = "always-show-ribbon"
    qat_visible: bool = True

    def set_layout(self, mode: str) -> None:
        if mode not in ("classic", "simplified"):
            raise ValueError(f"Unsupported ribbon layout: {mode}")
        self.ribbon_layout = mode

    def save(self, path: Path) -> None:
        _atomic_write_json(path, {
            "appId": self.app_id,
            "ribbonLayout": self.ribbon_layout,
            "ribbonMode": self.ribbon_mode,
            "qatVisible": self.qat_visible,
        })

    @classmethod
    def load(cls, path: Path, app_id: str) -> "RibbonLayoutPreferences":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            app_id=data.get("appId", app_id),
            ribbon_layout=data.get("ribbonLayout", "classic"),
            ribbon_mode=data.get("ribbonMode", "always-show-ribbon"),
            qat_visible=bool(data.get("qatVisible", True)),
        )


# ---------------------------------------------------------------------------
# 4. Shared command registry, Undo/Redo history list, and QAT pinning
# ---------------------------------------------------------------------------

@dataclass
class CommandState:
    command_id: str
    label: str
    enabled: bool = True
    checked: bool = False
    unavailable_reason: str = ""


class RibbonCommandRegistry:
    """Single source of truth for command state shared by Ribbon, QAT, and Alt+Q search."""

    def __init__(self) -> None:
        self._states: dict[str, CommandState] = {}
        self.invocations: list[tuple[str, str]] = []  # (surface, command_id)

    def register(self, state: CommandState) -> None:
        self._states[state.command_id] = state

    def state(self, command_id: str) -> CommandState:
        return self._states[command_id]

    def set_enabled(self, command_id: str, enabled: bool, reason: str = "") -> None:
        st = self._states[command_id]
        st.enabled = enabled
        st.unavailable_reason = "" if enabled else reason

    def invoke(self, surface: str, command_id: str) -> tuple[bool, str]:
        st = self._states[command_id]
        if not st.enabled:
            return False, st.unavailable_reason
        self.invocations.append((surface, command_id))
        return True, ""

    def as_search_result(self, command_id: str) -> shell_layout.SearchResultItem:
        st = self._states[command_id]
        return shell_layout.SearchResultItem(
            command_id=command_id,
            label=st.label,
            enabled=st.enabled,
            disabled_reason=st.unavailable_reason,
            availability_check=lambda cid=command_id: (
                self._states[cid].enabled,
                self._states[cid].unavailable_reason,
            ),
        )


@dataclass(frozen=True)
class UndoOp:
    """Reversible O(delta) edit operation replacing document[offset:offset+len(removed)] with inserted."""

    label: str
    offset: int
    removed: str
    inserted: str
    repeatable: bool = True


def _apply_op(text: str, op: UndoOp) -> str:
    return text[:op.offset] + op.inserted + text[op.offset + len(op.removed):]


def _revert_op(text: str, op: UndoOp) -> str:
    return text[:op.offset] + op.removed + text[op.offset + len(op.inserted):]


def _diff_to_op(label: str, before: str, after: str, repeatable: bool) -> UndoOp:
    """Compute minimal single-span (offset, removed, inserted) delta between before and after."""
    prefix = 0
    limit = min(len(before), len(after))
    while prefix < limit and before[prefix] == after[prefix]:
        prefix += 1
    suffix = 0
    max_suffix = limit - prefix
    while suffix < max_suffix and before[len(before) - 1 - suffix] == after[len(after) - 1 - suffix]:
        suffix += 1
    rem_end = len(before) - suffix
    ins_end = len(after) - suffix
    return UndoOp(label=label, offset=prefix, removed=before[prefix:rem_end], inserted=after[prefix:ins_end],
                  repeatable=repeatable)


class UndoRedoHistory:
    """Models shell.qat.undo (splitButton) and shell.qat.redo (upgraded from Word Repeat button to splitButton)."""

    def __init__(self, initial_text: str = "") -> None:
        self.document_text: str = initial_text
        self.undo_stack: list[UndoOp] = []
        self.redo_stack: list[UndoOp] = []
        self.last_repeatable: UndoOp | None = None
        self.preview_text: str | None = None

    @property
    def rendered_text(self) -> str:
        return self.preview_text if self.preview_text is not None else self.document_text

    def apply_op(self, op: UndoOp) -> None:
        self.document_text = _apply_op(self.document_text, op)
        self.undo_stack.append(op)
        self.redo_stack.clear()  # new edit after undo invalidates redo branch
        self.last_repeatable = op if op.repeatable else None
        self.preview_text = None

    def apply_edit(self, label: str, new_text: str, *, repeatable: bool = True) -> None:
        op = _diff_to_op(label, self.document_text, new_text, repeatable)
        self.apply_op(op)

    def redo_primary_mode(self) -> tuple[str, bool, str]:
        """Return (mode, enabled, unavailable_reason) for shell.qat.redo primary button."""
        if self.redo_stack:
            return ("Redo", True, "")
        if self.last_repeatable is not None:
            return ("Repeat", True, "")
        return ("Can't Repeat", False, "Nothing to redo or repeat")

    def invoke_redo_primary(self) -> bool:
        mode, enabled, _ = self.redo_primary_mode()
        if not enabled:
            return False
        if mode == "Redo":
            return self.commit_redo_count(1)
        # Repeat: replay the last repeatable delta at the current caret/end position.
        last = self.last_repeatable
        assert last is not None
        if last.removed and not last.inserted:
            del_len = len(last.removed)
            start = max(0, min(last.offset, len(self.document_text)) - del_len)
            if start == min(last.offset, len(self.document_text)):
                return False
            actual_removed = self.document_text[start:start + del_len]
            op = UndoOp(f"Repeat {last.label}", start, actual_removed, "", repeatable=True)
        elif last.inserted and not last.removed:
            pos = min(last.offset + len(last.inserted), len(self.document_text))
            op = UndoOp(f"Repeat {last.label}", pos, "", last.inserted, repeatable=True)
        else:
            pos = min(last.offset, len(self.document_text))
            actual_removed = self.document_text[pos:pos + len(last.removed)]
            op = UndoOp(f"Repeat {last.label}", pos, actual_removed, last.inserted, repeatable=True)
        self.apply_op(op)
        return True

    def preview_undo(self, count: int) -> str:
        if count < 1 or count > len(self.undo_stack):
            raise ValueError(f"Invalid undo preview count {count}")
        text = self.document_text
        for i in range(1, count + 1):
            text = _revert_op(text, self.undo_stack[-i])
        self.preview_text = text
        return text

    def preview_redo(self, count: int) -> str:
        if count < 1 or count > len(self.redo_stack):
            raise ValueError(f"Invalid redo preview count {count}")
        text = self.document_text
        for i in range(1, count + 1):
            text = _apply_op(text, self.redo_stack[-i])
        self.preview_text = text
        return text

    def cancel_preview(self) -> None:
        self.preview_text = None

    def commit_undo_count(self, count: int) -> bool:
        if count < 1 or count > len(self.undo_stack):
            return False
        self.preview_text = None
        for _ in range(count):
            op = self.undo_stack.pop()
            self.document_text = _revert_op(self.document_text, op)
            self.redo_stack.append(op)
        return True

    def commit_redo_count(self, count: int) -> bool:
        if count < 1 or count > len(self.redo_stack):
            return False
        self.preview_text = None
        for _ in range(count):
            op = self.redo_stack.pop()
            self.document_text = _apply_op(self.document_text, op)
            self.undo_stack.append(op)
        return True


class QatPinStore:
    """Persists Quick Access Toolbar pinned commands in exact user order (D03 T01 §13)."""

    DEFAULT_PINS: tuple[str, ...] = ("shell.qat.save", "shell.qat.undo", "shell.qat.redo")

    def __init__(self, pinned: list[str] | None = None) -> None:
        self.pinned: list[str] = list(self.DEFAULT_PINS) if pinned is None else list(pinned)

    def pin(self, command_id: str) -> bool:
        if command_id in self.pinned:
            return False
        self.pinned.append(command_id)
        return True

    def unpin(self, command_id: str) -> bool:
        if command_id not in self.pinned:
            return False
        self.pinned.remove(command_id)
        return True

    def save(self, path: Path) -> None:
        _atomic_write_json(path, {"pinned": self.pinned})

    @classmethod
    def load(cls, path: Path) -> "QatPinStore":
        data = json.loads(path.read_text(encoding="utf-8"))
        if "pinned" in data:
            return cls(list(data["pinned"]))
        return cls(None)


# ---------------------------------------------------------------------------
# 5. Chapter and measurement validator
# ---------------------------------------------------------------------------

def _extract_ribbon_chapter(spec_text: str) -> str:
    m = re.search(r"(?m)^## Ribbon[ \t]*$", spec_text)
    if not m:
        return ""
    rest = spec_text[m.end():]
    nxt = re.search(r"(?m)^## [^\n]+$", rest)
    return rest[:nxt.start()] if nxt else rest


def _all_inventory_records(inv_root: Path) -> dict[str, dict]:
    by_id: dict[str, dict] = {}
    for p in sorted(inv_root.rglob("*.json")):
        if p.name in ("baseline.json", "schema.json", "authoring.json"):
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for rec in data:
                if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                    by_id[rec["id"]] = rec
    return by_id


def _parse_measured_tables(chapter: str) -> dict[tuple[str, str, int], tuple[int, str]]:
    """Parse Measured Word Home and Independent Word Insert tables into {(tab, group, client_w): (width_px, state)}."""
    cells: dict[tuple[str, str, int], tuple[int, str]] = {}
    cell_re = re.compile(r"`(\d+)\s*px`\s*\(`(large|medium|small|collapsed)`\)")

    # Home table: | Group | `1920 px` | `1366 px` | `1024 px` | `800 px` |
    home_m = re.search(
        r"Measured \*\*Word Home\*\*.*?\n\n((?:\|[^\n]+\n)+)",
        chapter,
        flags=re.DOTALL,
    )
    if home_m:
        widths = (1920, 1366, 1024, 800)
        for row in home_m.group(1).splitlines()[2:]:
            parts = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(parts) != 5:
                continue
            grp = parts[0]
            for w_px, col in zip(widths, parts[1:]):
                cm = cell_re.search(col)
                if cm:
                    cells[("Home", grp, w_px)] = (int(cm.group(1)), cm.group(2))

    # Insert table: | Group | `1920 px` | `1024 px` | Group | `1920 px` | `1024 px` |
    ins_m = re.search(
        r"Independent \*\*Word Insert\*\*.*?\n\n((?:\|[^\n]+\n)+)",
        chapter,
        flags=re.DOTALL,
    )
    if ins_m:
        for row in ins_m.group(1).splitlines()[2:]:
            parts = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(parts) != 6:
                continue
            for base in (0, 3):
                grp = parts[base]
                for w_px, col in ((1920, parts[base + 1]), (1024, parts[base + 2])):
                    cm = cell_re.search(col)
                    if cm:
                        cells[("Insert", grp, w_px)] = (int(cm.group(1)), cm.group(2))
    return cells


def _parse_visible_controls(
    chapter: str,
) -> tuple[dict[tuple[str, int], int], dict[tuple[str, str, int], list[str]], list[str]]:
    """Parse per-width direct-control totals, per-group ordered visible control IDs, and duplicate diagnostics."""
    totals: dict[tuple[str, int], int] = {}
    controls: dict[tuple[str, str, int], list[str]] = {}
    duplicates: list[str] = []
    line_re = re.compile(r"^- \*\*(Home|Insert) `(\d+) px` \((\d+) direct controls\):\*\* (.+)$")
    for line in chapter.splitlines():
        m = line_re.match(line.strip())
        if not m:
            continue
        tab_name, w_px, total_cnt, body = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        row_key = (tab_name, w_px)
        if row_key in totals:
            duplicates.append(f"duplicate visible-controls row for {tab_name}@{w_px}")
        totals[row_key] = total_cnt
        for seg in body.split(";"):
            seg = seg.strip()
            if ":" not in seg:
                continue
            grp_lbl, rhs = seg.split(":", 1)
            grp_lbl = grp_lbl.strip()
            cids = re.findall(r"`([A-Za-z0-9._-]+)`", rhs)
            grp_key = (tab_name, grp_lbl, w_px)
            if grp_key in controls:
                duplicates.append(f"duplicate visible-controls group for {tab_name}/{grp_lbl}@{w_px}")
            controls[grp_key] = cids
    return totals, controls, duplicates


def validate_ribbon_spec(
    *,
    spec_path: Path = DEFAULT_SPEC,
    schema_path: Path = DEFAULT_SCHEMA,
    word_ribbon_path: Path = DEFAULT_WORD_RIBBON,
    measurements_path: Path = DEFAULT_MEASUREMENTS,
    inventory_root: Path = ROOT / "design" / "inventory",
) -> list[str]:
    """Validate design/SPEC.md ## Ribbon against schema.json, word/ribbon.json, and retained measurements."""
    problems: list[str] = []
    spec_text = spec_path.read_text(encoding="utf-8")
    chapter = _extract_ribbon_chapter(spec_text)
    if not chapter:
        return [f"{spec_path}: missing '## Ribbon' chapter"]

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema_types: list[str] = schema["$defs"]["record"]["properties"]["controlType"]["enum"]
    for ctype in schema_types:
        if f"`{ctype}`" not in chapter:
            problems.append(f"{spec_path}: ## Ribbon missing specification for schema controlType `{ctype}`")

    for state in REQUIRED_STATES:
        if state not in chapter.lower():
            problems.append(f"{spec_path}: ## Ribbon missing state `{state}`")

    # Verify every captured controlType in design/inventory/ has >= 1 matching-type record ID cited INSIDE ## Ribbon.
    all_records = _all_inventory_records(inventory_root)
    cited_ids = set(re.findall(r"`((?:shell|word|excel|powerpoint|visio|project|outlook)\.[A-Za-z0-9._-]+)`", chapter))
    captured_types = sorted({r["controlType"] for r in all_records.values() if r.get("controlType")})
    for ctype in captured_types:
        matched = [rid for rid in cited_ids if rid in all_records and all_records[rid].get("controlType") == ctype]
        if not matched:
            problems.append(
                f"{spec_path}: ## Ribbon must cite at least one inventory ID with controlType `{ctype}`"
            )

    # Verify all 27 Word ribbon tabs (11 main + 16 contextual) are cited inside ## Ribbon.
    word_ribbon = json.loads(word_ribbon_path.read_text(encoding="utf-8"))
    word_tabs = [r["id"] for r in word_ribbon if r.get("kind") in ("tab", "contextualTab")]
    for tid in word_tabs:
        if f"`{tid}`" not in chapter:
            problems.append(f"{spec_path}: ## Ribbon missing Word tab citation `{tid}`")

    # Verify required styles gallery, KeyTips, QAT, and Ribbon Display citations.
    for req_id in (
        "word.home.styles.styles",
        "word.home.styles.styles.normal",
        "shell.keytips.layer",
        "shell.keytips.file",
        "shell.qat.undo",
        "shell.qat.redo",
        "shell.ribbonDisplay.button",
    ):
        if f"`{req_id}`" not in chapter:
            problems.append(f"{spec_path}: ## Ribbon missing required citation `{req_id}`")

    # Parse visible-controls block unconditionally so duplicate rows/groups are reported even if measurements are absent.
    vis_totals, vis_controls, vis_dups = _parse_visible_controls(chapter)
    for dup_err in vis_dups:
        problems.append(f"{spec_path}: ## Ribbon {dup_err}")

    # Cross-check retained live measurements against solver and ## Ribbon chapter tables cell-by-cell.
    if not measurements_path.is_file():
        problems.append(f"{measurements_path}: missing retained ribbon scaling measurement artifact")
    else:
        meas = json.loads(measurements_path.read_text(encoding="utf-8"))
        tabs = meas.get("tabs", {})
        table_cells = _parse_measured_tables(chapter)
        for tab_name, expected_widths, specs in (
            ("Home", (1920, 1366, 1024, 800), WORD_HOME_SCALE_SPECS),
            ("Insert", (1920, 1024), WORD_INSERT_SCALE_SPECS),
        ):
            if tab_name not in tabs:
                problems.append(f"{measurements_path}: missing measured tab {tab_name!r}")
                continue
            by_w = {w["requestedWidth"]: w for w in tabs[tab_name].get("widths", [])}
            for w_px in expected_widths:
                if w_px not in by_w:
                    problems.append(f"{measurements_path}: tab {tab_name!r} missing width {w_px}")
                    continue
                entry = by_w[w_px]
                if abs(entry.get("achievedWidth", 0) - w_px) > 2:
                    problems.append(
                        f"{measurements_path}: tab {tab_name!r} width {w_px} achieved {entry.get('achievedWidth')}"
                    )
                measured_groups = entry.get("groups", [])
                expected_total = sum(len(g.get("controls", [])) for g in measured_groups)
                if vis_totals.get((tab_name, w_px)) != expected_total:
                    problems.append(
                        f"{spec_path}: ## Ribbon direct-control total mismatch for {tab_name}@{w_px}: "
                        f"spec={vis_totals.get((tab_name, w_px))!r} != measured={expected_total}"
                    )
                solved_layout = solve_ribbon_layout(specs, w_px)
                solved_by_label = {g.label: g for g in solved_layout.visible_groups}
                for g in measured_groups:
                    lbl = g["label"]
                    m_width = int(g["bounds"]["width"])
                    m_state = g["state"]
                    m_ctrl_ids = [c["id"] for c in g.get("controls", [])]
                    # 1. Verify solver state and width match live measurement (or documented intentional improvement).
                    sg = solved_by_label.get(lbl)
                    if sg is None:
                        problems.append(f"{measurements_path}: solver omitted group {tab_name}/{lbl}@{w_px}")
                    else:
                        if sg.state != m_state:
                            problems.append(
                                f"{measurements_path}: solver state mismatch on {tab_name}/{lbl}@{w_px}: "
                                f"solved={sg.state} != measured={m_state}"
                            )
                        imp = DOCUMENTED_WIDTH_IMPROVEMENTS.get((tab_name, w_px, lbl))
                        expected_solver_w = imp[0] if (imp and imp[1] == m_width) else m_width
                        if sg.width != expected_solver_w:
                            problems.append(
                                f"{measurements_path}: solver width mismatch on {tab_name}/{lbl}@{w_px}: "
                                f"solved={sg.width} != expected={expected_solver_w} (measured={m_width})"
                            )
                    # 2. Verify ## Ribbon table cell matches exact (width_px, state) for (tab, group, client_w).
                    cell = table_cells.get((tab_name, lbl, w_px))
                    if cell != (m_width, m_state):
                        problems.append(
                            f"{spec_path}: ## Ribbon table cell mismatch for {tab_name}/{lbl}@{w_px}: "
                            f"table={cell!r} != measured={(m_width, m_state)!r}"
                        )
                    # 3. Verify ## Ribbon visible-controls list matches exact ordered control IDs for (tab, group, w_px).
                    spec_ctrls = vis_controls.get((tab_name, lbl, w_px))
                    if spec_ctrls != m_ctrl_ids:
                        problems.append(
                            f"{spec_path}: ## Ribbon visible controls mismatch for {tab_name}/{lbl}@{w_px}: "
                            f"spec={spec_ctrls!r} != measured={m_ctrl_ids!r}"
                        )

    # Verify Simplified Ribbon partition covers every applicable command on all 27 Word tabs exactly once.
    for tid in word_tabs:
        part = derive_simplified_tab(tid, word_ribbon)
        combined = part["primary"] + part["overflow"]
        if len(combined) != len(set(combined)) or sorted(combined) != sorted(part["allOrdered"]):
            problems.append(f"Simplified Ribbon partition mismatch on `{tid}`")

    return problems
