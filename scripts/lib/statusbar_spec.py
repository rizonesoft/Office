# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Status bar layout, customize-menu persistence, Zoom dialog and SPEC validator (D02 T02 §6)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile

try:
    from shell_layout import AutoSaveModel, SearchResultItem
except ImportError:
    from scripts.lib.shell_layout import AutoSaveModel, SearchResultItem

ROOT = Path(__file__).resolve().parents[2]
CHROME_PATH = ROOT / "design" / "inventory" / "shell" / "chrome.json"
STATUSBAR_PATH = ROOT / "design" / "inventory" / "word" / "statusbar.json"
TOKENS_PATH = ROOT / "design" / "tokens" / "tokens.json"
SPEC_PATH = ROOT / "design" / "SPEC.md"

WORD_ZOOM_MIN = 10
WORD_ZOOM_MAX = 500
WORD_ZOOM_STEP = 10
WORD_ZOOM_PRESETS = (200, 100, 75)
WORD_ZOOM_FIT_MODES = ("page-width", "text-width", "whole-page", "many-pages")
WORD_VIEWS = ("read-mode", "print-layout", "web-layout", "draft")
ZOOM_DIALOG_ENABLED_VIEWS = frozenset({"print-layout", "web-layout", "draft"})

# Right-zone and left-zone overflow yield order (lowest priority yields first when width collides).
RIGHT_YIELD_ORDER = (
    "word.statusbar.right.display-settings",
    "word.statusbar.right.focus",
    "word.statusbar.right.read-mode",
    "word.statusbar.right.print-layout",
    "word.statusbar.right.web-layout",
    "word.statusbar.right.zoom-out",
    "word.statusbar.right.zoom",
    "word.statusbar.right.zoom-in",
)
LEFT_YIELD_ORDER = (
    "word.statusbar.left.accessibility-checker",
    "word.statusbar.left.macro-recording",
    "word.statusbar.left.text-predictions",
    "word.statusbar.left.language",
    "word.statusbar.left.coauthoring-mode",
    "word.statusbar.left.word-count",
    "word.statusbar.left.page-number",
)

# Complete mapping of all 21 always-eligible Word customize menu entries to their bar control ID(s).
MENU_TO_BAR_ITEMS = {
    "Formatted Page Number": ("word.statusbar.left.formatted-page-number",),
    "Section": ("word.statusbar.left.section",),
    "Page Number": ("word.statusbar.left.page-number",),
    "Vertical Page Position": ("word.statusbar.left.vertical-page-position",),
    "Line Number": ("word.statusbar.left.line-number",),
    "Column": ("word.statusbar.left.column",),
    "Word Count": ("word.statusbar.left.word-count",),
    "Character Count (with spaces)": ("word.statusbar.left.character-count-with-spaces",),
    "Coauthoring Mode": ("word.statusbar.left.coauthoring-mode",),
    "Language": ("word.statusbar.left.language",),
    "Track Changes": ("word.statusbar.left.track-changes",),
    "Text Predictions": ("word.statusbar.left.text-predictions",),
    "Caps Lock": ("word.statusbar.left.caps-lock",),
    "Overtype": ("word.statusbar.left.overtype",),
    "Selection Mode": ("word.statusbar.left.selection-mode",),
    "Macro Recording": ("word.statusbar.left.macro-recording",),
    "Accessibility Checker": ("word.statusbar.left.accessibility-checker",),
    "Focus": ("word.statusbar.right.focus",),
    "View Shortcuts": (
        "word.statusbar.right.read-mode",
        "word.statusbar.right.print-layout",
        "word.statusbar.right.web-layout",
    ),
    "Zoom Slider": (
        "word.statusbar.right.zoom-out",
        "word.statusbar.right.zoom",
        "word.statusbar.right.zoom-in",
    ),
    "Zoom": ("word.statusbar.right.zoom-2",),
}

# Remaining 7 conditional document-state menu entries (21 + 7 = all 28 Customize Status Bar items).
CONDITIONAL_STATE_ITEMS = frozenset({
    "Spelling and Grammar Check",
    "Label",
    "Signatures",
    "Information Management Policy",
    "Permissions",
    "Upload Status",
    "Document Updates Available",
})

# Exact measured inter-item trailing gaps (fhd-100: all 24 items match word/statusbar.json bounds to 0 px;
# intra-group left-zone items abut at 0 px, inter-group boundaries use 3 px).
_LEFT_TRAILING_GAP = {
    "word.statusbar.left.formatted-page-number": 0,
    "word.statusbar.left.section": 0,
    "word.statusbar.left.page-number": 0,
    "word.statusbar.left.vertical-page-position": 0,
    "word.statusbar.left.line-number": 0,
    "word.statusbar.left.word-count": 0,
    "word.statusbar.left.track-changes": 0,
    "word.statusbar.left.overtype": 0,
    "word.statusbar.left.macro-recording": 0,
}
_RIGHT_TRAILING_GAP = {
    "word.statusbar.right.focus": 3,
    "word.statusbar.right.web-layout": 1,
}
DEFAULT_UNMEASURED_ITEM_WIDTH = 64

# Verifiable fallback routes for EVERY status bar item (all 16 captured + 10 uncaptured + 7 conditional = 33 items).
DISPLACED_FALLBACKS = {
    "word.statusbar.right.display-settings": {
        "route": "search-and-options",
        "targetCommand": "word.options.display",
        "searchQuery": "Display Settings",
        "owner": "D02 T02 §5 (word.options.display)",
    },
    "word.statusbar.right.focus": {
        "route": "ribbon-and-search",
        "targetCommand": "word.view.immersive.focus",
        "searchQuery": "Focus",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.right.read-mode": {
        "route": "ribbon-and-search",
        "targetCommand": "word.view.views.read-mode",
        "searchQuery": "Read Mode",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.right.print-layout": {
        "route": "ribbon-and-search",
        "targetCommand": "word.view.views.print-layout",
        "searchQuery": "Print Layout",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.right.web-layout": {
        "route": "ribbon-and-search",
        "targetCommand": "word.view.views.web-layout",
        "searchQuery": "Web Layout",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.right.zoom-out": {
        "route": "shortcut-and-dialog",
        "targetCommand": "word.shortcut.zoom-out",
        "searchQuery": "Zoom Out",
        "owner": "D02 T02 §6",
    },
    "word.statusbar.right.zoom": {
        "route": "dialog",
        "targetCommand": "word.view.zoom.zoom",
        "searchQuery": "Zoom",
        "owner": "D02 T02 §6",
    },
    "word.statusbar.right.zoom-in": {
        "route": "shortcut-and-dialog",
        "targetCommand": "word.shortcut.zoom-in",
        "searchQuery": "Zoom In",
        "owner": "D02 T02 §6",
    },
    "word.statusbar.left.accessibility-checker": {
        "route": "ribbon-and-search",
        "targetCommand": "word.review.accessibility.check-accessibility.check-accessibility",
        "searchQuery": "Check Accessibility",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.macro-recording": {
        "route": "ribbon-and-search",
        "targetCommand": "word.view.macros.macros.record-macro",
        "searchQuery": "Record Macro",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.text-predictions": {
        "route": "search-and-options",
        "targetCommand": "word.options.advanced",
        "searchQuery": "Text Predictions",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.language": {
        "route": "ribbon-and-search",
        "targetCommand": "word.review.language.language.set-proofing-language",
        "searchQuery": "Set Proofing Language",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.coauthoring-mode": {
        "route": "titlebar-and-search",
        "targetCommand": "shell.titlebar.autosave",
        "searchQuery": "Coauthoring",
        "owner": "D02 T02 §3",
    },
    "word.statusbar.left.word-count": {
        "route": "ribbon-and-search",
        "targetCommand": "word.review.proofing.word-count",
        "searchQuery": "Word Count",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.page-number": {
        "route": "ribbon-and-search",
        "targetCommand": "word.panes.navigation",
        "searchQuery": "Navigation Pane",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.formatted-page-number": {
        "route": "ribbon-and-search",
        "targetCommand": "word.panes.navigation",
        "searchQuery": "Formatted Page Number",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.section": {
        "route": "ribbon-and-search",
        "targetCommand": "word.panes.navigation",
        "searchQuery": "Section",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.vertical-page-position": {
        "route": "ribbon-and-search",
        "targetCommand": "word.dialogs.page-setup",
        "searchQuery": "Vertical Page Position",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.line-number": {
        "route": "ribbon-and-search",
        "targetCommand": "word.dialogs.find-and-replace",
        "searchQuery": "Line Number",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.column": {
        "route": "ribbon-and-search",
        "targetCommand": "word.dialogs.find-and-replace",
        "searchQuery": "Column",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.character-count-with-spaces": {
        "route": "ribbon-and-search",
        "targetCommand": "word.review.proofing.word-count",
        "searchQuery": "Character Count",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.track-changes": {
        "route": "ribbon-and-search",
        "targetCommand": "word.review.tracking.track-changes",
        "searchQuery": "Track Changes",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.caps-lock": {
        "route": "search-and-options",
        "targetCommand": "word.options.accessibility",
        "searchQuery": "Caps Lock",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.overtype": {
        "route": "search-and-options",
        "targetCommand": "word.options.advanced",
        "searchQuery": "Overtype",
        "owner": "D02 T02 §7",
    },
    "word.statusbar.left.selection-mode": {
        "route": "search-and-options",
        "targetCommand": "word.options.advanced",
        "searchQuery": "Selection Mode",
        "owner": "D02 T02 §7",
    },
    "state:Spelling and Grammar Check": {
        "route": "ribbon-and-search",
        "targetCommand": "word.panes.editor",
        "searchQuery": "Spelling and Grammar Check",
        "owner": "D02 T02 §7",
    },
    "state:Label": {
        "route": "ribbon-and-search",
        "targetCommand": "word.backstage.info",
        "searchQuery": "Sensitivity Label",
        "owner": "D02 T02 §5",
    },
    "state:Signatures": {
        "route": "backstage-and-search",
        "targetCommand": "word.backstage.info.protect-document",
        "searchQuery": "Signatures",
        "owner": "D02 T02 §5",
    },
    "state:Information Management Policy": {
        "route": "backstage-and-search",
        "targetCommand": "word.backstage.info",
        "searchQuery": "Information Management Policy",
        "owner": "D02 T02 §5",
    },
    "state:Permissions": {
        "route": "backstage-and-search",
        "targetCommand": "word.backstage.info.protect-document",
        "searchQuery": "Permissions",
        "owner": "D02 T02 §5",
    },
    "state:Upload Status": {
        "route": "backstage-and-search",
        "targetCommand": "word.backstage.info",
        "searchQuery": "Upload Status",
        "owner": "D02 T02 §5",
    },
    "state:Document Updates Available": {
        "route": "backstage-and-search",
        "targetCommand": "word.backstage.info",
        "searchQuery": "Document Updates Available",
        "owner": "D02 T02 §5",
    },
}


@dataclass(frozen=True)
class BarRect:
    x: int
    y: int
    width: int
    height: int


def _statusbar_height(tokens_data: dict | None) -> int:
    if tokens_data:
        node = tokens_data.get("size", {}).get("statusbarHeight", {})
        val = node.get("$value")
        if isinstance(val, dict) and isinstance(val.get("value"), (int, float)):
            return int(val["value"])
    return 22


def _has_exact_id(text: str, identifier: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9._-]){re.escape(identifier)}(?![A-Za-z0-9._-])", text) is not None


class StatusBarPreferences:
    """Per-user, per-app status bar customization model with atomic temp-file-then-replace persistence."""

    def __init__(self, initial_checks: dict[str, bool], *, app: str = "word") -> None:
        self.app = app
        self.checks: dict[str, bool] = {k: bool(v) for k, v in initial_checks.items()}
        self.active_states: set[str] = set()
        self.menu_open: bool = False
        self.active_focus: str = "document"
        self.prior_focus: str = "document"

    def open_menu(self, *, from_focus: str = "word.statusbar") -> None:
        self.prior_focus = from_focus
        self.active_focus = "word.statusbar.customize"
        self.menu_open = True

    def close_menu(self) -> None:
        self.menu_open = False
        self.active_focus = self.prior_focus

    def toggle(self, label: str) -> bool:
        if label not in self.checks:
            raise KeyError(f"unknown status bar customize item {label!r}")
        self.checks[label] = not self.checks[label]
        return self.checks[label]

    def set_document_state(self, label: str, active: bool) -> None:
        if label not in CONDITIONAL_STATE_ITEMS:
            raise KeyError(f"unknown conditional status bar state {label!r}")
        if active:
            self.active_states.add(label)
        else:
            self.active_states.discard(label)

    def visible_bar_ids(self) -> list[str]:
        """Return visible bar item IDs given current ticks (all 28 entries) and conditional document states."""
        visible: list[str] = ["word.statusbar.right.display-settings"]
        for label, bar_ids in MENU_TO_BAR_ITEMS.items():
            if self.checks.get(label, False):
                visible.extend(bar_ids)
        for label in sorted(CONDITIONAL_STATE_ITEMS):
            if self.checks.get(label, False) and label in self.active_states:
                visible.append(f"state:{label}")
        return visible

    def save_atomic(self, path: Path) -> None:
        """Persist preferences via temp-file-then-replace (D03 T01 §13 pattern)."""
        payload = json.dumps({"app": self.app, "checks": self.checks}, indent=2, sort_keys=True) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".statusbar-", suffix=".tmp", dir=str(path.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(payload)
            os.replace(tmp_path, path)
        except BaseException:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    @classmethod
    def load(cls, path: Path) -> "StatusBarPreferences":
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(raw["checks"], app=raw.get("app", "word"))


def compute_statusbar_layout(
    window_w: int,
    statusbar_records: list[dict],
    *,
    preferences: StatusBarPreferences | None = None,
    tokens_data: dict | None = None,
    y_origin: int = 1010,
    autosave_model: AutoSaveModel | None = None,
    is_cloud_backed: bool = False,
    is_protected_view: bool = False,
) -> dict:
    """Compute non-overlapping left/right status bar item rectangles respecting visibility preferences and overflow."""
    bar_h = _statusbar_height(tokens_data)
    item_h = max(1, bar_h - 1)
    allowed_ids = set(preferences.visible_bar_ids()) if preferences is not None else None

    left_items = [
        (r["id"], int(r["bounds"]["width"]))
        for r in sorted(
            (x for x in statusbar_records if x.get("parent") == "word.statusbar.left" and isinstance(x.get("bounds"), dict)),
            key=lambda x: x.get("order", 0),
        )
        if allowed_ids is None or r["id"] in allowed_ids
    ]
    if allowed_ids is not None:
        present_left = {iid for iid, _ in left_items}
        # Represent enabled uncaptured/conditional items (awaiting D02 T01 §39/§46 bounds) in left-zone layout.
        for iid in preferences.visible_bar_ids():
            if iid not in present_left and (iid.startswith("word.statusbar.left.") or iid.startswith("state:")):
                left_items.append((iid, DEFAULT_UNMEASURED_ITEM_WIDTH))
                present_left.add(iid)
    right_items = [
        (r["id"], int(r["bounds"]["width"]))
        for r in sorted(
            (x for x in statusbar_records if x.get("parent") == "word.statusbar.right" and isinstance(x.get("bounds"), dict)),
            key=lambda x: x.get("order", 0),
        )
        if allowed_ids is None or r["id"] in allowed_ids
    ]

    min_zone_gap = 8
    displaced: list[str] = []

    def left_zone_width(items: list[tuple[str, int]]) -> int:
        if not items:
            return 0
        total = 4
        for idx, (iid, w) in enumerate(items):
            total += w
            if idx < len(items) - 1:
                total += _LEFT_TRAILING_GAP.get(iid, 3)
        return total

    def right_zone_width(items: list[tuple[str, int]]) -> int:
        if not items:
            return 0
        total = 0
        for idx, (iid, w) in enumerate(items):
            total += w
            if idx < len(items) - 1:
                total += _RIGHT_TRAILING_GAP.get(iid, 0)
        return total

    # Yield right-zone optional items first, then left-zone indicators right-to-left, keeping zoom percentage pinned.
    active_left = list(left_items)
    active_right = list(right_items)
    for victim in RIGHT_YIELD_ORDER:
        if left_zone_width(active_left) + right_zone_width(active_right) + min_zone_gap <= window_w:
            break
        if any(iid == victim for iid, _ in active_right):
            active_right = [(iid, w) for iid, w in active_right if iid != victim]
            displaced.append(victim)
    # Yield any dynamically added left-zone items before captured left items if narrow width still collides.
    extra_left_victims = [iid for iid, _ in reversed(active_left) if iid not in LEFT_YIELD_ORDER]
    for victim in extra_left_victims + list(LEFT_YIELD_ORDER):
        if left_zone_width(active_left) + right_zone_width(active_right) + min_zone_gap <= window_w:
            break
        if any(iid == victim for iid, _ in active_left):
            active_left = [(iid, w) for iid, w in active_left if iid != victim]
            displaced.append(victim)

    rects: dict[str, BarRect] = {}
    rz_w = right_zone_width(active_right)
    right_start = max(0, window_w - rz_w)
    rx = right_start
    for idx, (iid, w) in enumerate(active_right):
        rects[iid] = BarRect(rx, y_origin + 1, min(w, max(0, window_w - rx)), item_h)
        rx += w + (_RIGHT_TRAILING_GAP.get(iid, 0) if idx < len(active_right) - 1 else 0)

    lx = 4
    for idx, (iid, w) in enumerate(active_left):
        rects[iid] = BarRect(lx, y_origin + 1, w, item_h)
        lx += w + (_LEFT_TRAILING_GAP.get(iid, 3) if idx < len(active_left) - 1 else 0)

    fallbacks = {iid: dict(DISPLACED_FALLBACKS[iid]) for iid in displaced}
    active_model = autosave_model if autosave_model is not None else AutoSaveModel(is_cloud_backed=is_cloud_backed)
    item_states: dict[str, dict[str, object]] = {}
    for iid in rects:
        enabled, reason = evaluate_statusbar_item_availability(
            iid, autosave_model=active_model, is_protected_view=is_protected_view
        )
        item_states[iid] = {"enabled": enabled, "disabledReason": reason}

    return {
        "bar": BarRect(0, y_origin, window_w, bar_h),
        "leftZone": BarRect(0, y_origin, max(0, right_start), bar_h),
        "rightZone": BarRect(right_start, y_origin, max(0, window_w - right_start), bar_h),
        "items": rects,
        "itemStates": item_states,
        "displaced": displaced,
        "displacedFallbacks": fallbacks,
    }


def evaluate_statusbar_item_availability(
    item_id: str,
    *,
    autosave_model: AutoSaveModel | None = None,
    is_cloud_backed: bool = False,
    is_protected_view: bool = False,
) -> tuple[bool, str]:
    """Single source of truth for status-bar item and Alt+Q fallback availability and disabled reason."""
    if item_id == "word.statusbar.left.coauthoring-mode":
        model = autosave_model if autosave_model is not None else AutoSaveModel(is_cloud_backed=is_cloud_backed)
        return model.evaluate_availability()
    if item_id == "word.statusbar.left.macro-recording" and is_protected_view:
        return False, "Macro Recording is disabled in Protected View."
    return True, ""


def search_displaced_actions(query: str) -> list[dict]:
    """Query the shell search catalog for displaced status bar actions by label/query substring."""
    q = str(query).strip().casefold()
    if not q:
        return []
    matches: list[dict] = []
    for item_id, entry in DISPLACED_FALLBACKS.items():
        if q in entry["searchQuery"].casefold() or q == item_id.casefold():
            matches.append({"itemId": item_id, **entry})
    matches.sort(key=lambda m: (m["searchQuery"].casefold() != q and m["itemId"].casefold() != q, m["itemId"]))
    return matches


def build_displaced_search_results(
    query: str,
    *,
    autosave_model: AutoSaveModel | None = None,
    is_cloud_backed: bool = False,
    is_protected_view: bool = False,
) -> list[SearchResultItem]:
    """Build SearchResultItem entries for Alt+Q using the same live availability decision as the status bar."""
    active_model = autosave_model if autosave_model is not None else AutoSaveModel(is_cloud_backed=is_cloud_backed)
    results: list[SearchResultItem] = []
    for hit in search_displaced_actions(query):
        iid = hit["itemId"]
        enabled, reason = evaluate_statusbar_item_availability(
            iid,
            autosave_model=active_model,
            is_protected_view=is_protected_view,
        )
        results.append(
            SearchResultItem(
                command_id=hit["targetCommand"],
                label=hit["searchQuery"],
                enabled=enabled,
                disabled_reason=reason,
                availability_check=lambda item_id=iid: evaluate_statusbar_item_availability(
                    item_id,
                    autosave_model=active_model,
                    is_protected_view=is_protected_view,
                ),
            )
        )
    return results


class ZoomController:
    """Word status bar + ribbon Zoom controller and shared Zoom dialog (word.view.zoom.zoom) contract."""

    def __init__(self, *, min_pct: int = WORD_ZOOM_MIN, max_pct: int = WORD_ZOOM_MAX, initial: int = 100) -> None:
        self.min_pct = min_pct
        self.max_pct = max_pct
        self.percent = max(min_pct, min(max_pct, initial))
        self.fit_mode: str | None = None
        self.view_mode = "print-layout"
        self.dialog_open = False
        self.dialog_entry_point = ""
        self.dialog_draft = str(self.percent)
        self.dialog_error = ""

    def step_in(self) -> int:
        self.fit_mode = None
        self.percent = min(self.max_pct, self.percent + WORD_ZOOM_STEP)
        return self.percent

    def step_out(self) -> int:
        self.fit_mode = None
        self.percent = max(self.min_pct, self.percent - WORD_ZOOM_STEP)
        return self.percent

    def set_slider(self, value: int) -> int:
        clamped = max(self.min_pct, min(self.max_pct, int(value)))
        if 98 <= clamped <= 102:
            clamped = 100
        self.fit_mode = None
        self.percent = clamped
        return self.percent

    def set_view(self, view: str) -> str:
        if view not in WORD_VIEWS:
            raise ValueError(f"unknown view mode {view!r}")
        self.view_mode = view
        return self.view_mode

    def open_dialog(self, *, entry_point: str) -> bool:
        if entry_point not in ("word.statusbar.right.zoom-2", "word.view.zoom.zoom"):
            raise ValueError(f"unknown Zoom dialog entry point {entry_point!r}")
        if self.view_mode not in ZOOM_DIALOG_ENABLED_VIEWS:
            self.dialog_open = False
            self.dialog_error = f"Zoom dialog is unavailable in {self.view_mode} view."
            return False
        self.dialog_open = True
        self.dialog_entry_point = entry_point
        self.dialog_draft = str(self.percent)
        self.dialog_error = ""
        return True

    def apply_dialog_entry(self, raw_value: str) -> bool:
        """Validate custom integer entry within [min_pct, max_pct]; reject malformed or huge input safely."""
        if not self.dialog_open:
            return False
        text = str(raw_value).strip()
        if text.endswith("%"):
            text = text[:-1].strip()
        if not text or not re.fullmatch(r"-?\d+", text):
            self.dialog_error = f"Enter a whole number between {self.min_pct} and {self.max_pct}."
            return False
        if len(text.lstrip("-")) > 6:
            self.dialog_error = f"Zoom must be between {self.min_pct}% and {self.max_pct}%."
            return False
        val = int(text)
        if val < self.min_pct or val > self.max_pct:
            self.dialog_error = f"Zoom must be between {self.min_pct}% and {self.max_pct}%."
            return False
        self.percent = val
        self.fit_mode = None
        self.dialog_open = False
        self.dialog_error = ""
        return True

    def apply_dialog_fit_mode(self, mode: str, *, computed_percent: int | None = None) -> bool:
        """Apply one of WORD_ZOOM_FIT_MODES only when its resolved zoom percentage is known and within range."""
        if not self.dialog_open:
            return False
        if mode not in WORD_ZOOM_FIT_MODES:
            self.dialog_error = f"Unknown Zoom fit mode {mode!r}."
            return False
        if computed_percent is None or isinstance(computed_percent, bool) or not isinstance(computed_percent, int):
            self.dialog_error = "Fit mode requires a resolved zoom percentage before applying."
            return False
        if computed_percent < self.min_pct or computed_percent > self.max_pct:
            self.dialog_error = f"Resolved fit zoom must be between {self.min_pct}% and {self.max_pct}%."
            return False
        self.fit_mode = mode
        self.percent = computed_percent
        self.dialog_open = False
        self.dialog_error = ""
        return True

    def synced_controls(self) -> dict:
        """Return synchronized state of both status bar Zoom controls (slider and percentage button)."""
        return {
            "sliderPercent": self.percent,
            "buttonLabel": f"{self.percent}%",
            "fitMode": self.fit_mode,
        }

    def cancel_dialog(self) -> None:
        self.dialog_open = False
        self.dialog_error = ""
        self.dialog_draft = str(self.percent)


def _load_inventory_ids(inventory_root: Path) -> set[str]:
    """Collect all record IDs across shell and word inventory JSON files."""
    ids: set[str] = set()
    for folder in (inventory_root / "design" / "inventory" / "shell", inventory_root / "design" / "inventory" / "word"):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for rec in data:
                    if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                        ids.add(rec["id"])
    return ids


def validate_statusbar_spec(
    spec_text: str,
    statusbar_records: list[dict],
    chrome_records: list[dict],
    tokens_data: dict,
    *,
    fallbacks: dict[str, dict] | None = None,
    inventory_root: Path | None = None,
) -> list[str]:
    """Validate design/SPEC.md Status bar chapter against word/statusbar.json, shell/chrome.json and tokens.json."""
    problems: list[str] = []
    match = re.search(r"(?m)^## Status bar\s*$", spec_text)
    if not match:
        return ["design/SPEC.md: missing '## Status bar' chapter heading"]
    chapter = spec_text[match.end():]
    next_h2 = re.search(r"\n## (?!#)", chapter)
    if next_h2:
        chapter = chapter[:next_h2.start()]

    # 1. Exact token-boundary citations for all 10 shell.statusbar.* records and all 48 word.statusbar.* records.
    shell_sb_ids = sorted({
        r["id"] for r in chrome_records
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"].startswith("shell.statusbar.")
    })
    for sid in shell_sb_ids:
        if not _has_exact_id(chapter, sid):
            problems.append(f"design/SPEC.md Status bar chapter: missing exact citation for {sid}")

    word_sb_ids = [r["id"] for r in statusbar_records if isinstance(r, dict) and isinstance(r.get("id"), str)]
    for wid in word_sb_ids:
        if not _has_exact_id(chapter, wid):
            problems.append(f"design/SPEC.md Status bar chapter: missing exact citation for {wid}")

    # 2. Verify visible Word statusItem order and exact controlType in table rows.
    bar_items = sorted(
        (r for r in statusbar_records if r.get("kind") == "statusItem"),
        key=lambda r: (0 if r.get("parent") == "word.statusbar.left" else 1, r.get("order", 0)),
    )
    last_pos = -1
    for rec in bar_items:
        wid = rec["id"]
        ctype = rec["controlType"]
        row_match = re.search(rf"(?m)^\|[^\n]*`{re.escape(wid)}`[^\n]*$", chapter)
        if not row_match:
            problems.append(f"design/SPEC.md Status bar chapter: missing table row for statusItem {wid}")
            continue
        if row_match.start() < last_pos:
            problems.append(f"design/SPEC.md Status bar chapter: statusItem {wid} is out of inventory order")
        last_pos = row_match.start()
        if not _has_exact_id(row_match.group(0), ctype):
            problems.append(
                f"design/SPEC.md Status bar chapter: statusItem {wid} row must declare controlType `{ctype}`"
            )
        if wid == "word.statusbar.right.zoom-2" and re.search(r"\|\s*`?slider`?\s*\|", row_match.group(0)):
            problems.append("design/SPEC.md Status bar chapter: word.statusbar.right.zoom-2 must be button, not slider")

    # 3. Verify all 28 Customize Status Bar menuItem records in order with exact captured checked state.
    menu_items = sorted(
        (r for r in statusbar_records if r.get("kind") == "menuItem"),
        key=lambda r: r.get("order", 0),
    )
    last_menu_pos = -1
    for rec in menu_items:
        mid = rec["id"]
        checked_str = "checked" if rec.get("checked") is True else "unchecked"
        row_match = re.search(rf"(?m)^\|[^\n]*`{re.escape(mid)}`[^\n]*$", chapter)
        if not row_match:
            problems.append(f"design/SPEC.md Status bar chapter: missing table row for menuItem {mid}")
            continue
        if row_match.start() < last_menu_pos:
            problems.append(f"design/SPEC.md Status bar chapter: menuItem {mid} is out of inventory order")
        last_menu_pos = row_match.start()
        if not re.search(rf"\|\s*`?{checked_str}`?\s*\|", row_match.group(0)):
            problems.append(
                f"design/SPEC.md Status bar chapter: menuItem {mid} row must state captured state `{checked_str}`"
            )

    # 4. Exact token-boundary citations for required ribbon/shortcut/command IDs and contract terms.
    for req_id in (
        "size.statusbarHeight",
        "shell.titlebar.autosave",
        "word.view.zoom.zoom",
        "word.shortcut.zoom-in",
        "word.shortcut.zoom-out",
        "word.shortcut.zoom100",
        "word.command.hyperlink",
    ):
        if not _has_exact_id(chapter, req_id):
            problems.append(f"design/SPEC.md Status bar chapter: missing exact citation for {req_id}")

    # 4b. Verify every DISPLACED_FALLBACKS targetCommand exists in the inventory and coauthoring-mode targets autosave.
    active_fallbacks = DISPLACED_FALLBACKS if fallbacks is None else fallbacks
    inv_ids = _load_inventory_ids(inventory_root or ROOT)
    for item_id, entry in active_fallbacks.items():
        target = entry.get("targetCommand") if isinstance(entry, dict) else None
        if not isinstance(target, str) or target not in inv_ids:
            problems.append(f"DISPLACED_FALLBACKS[{item_id!r}]: unknown targetCommand {target!r}")
    coauth = active_fallbacks.get("word.statusbar.left.coauthoring-mode", {})
    coauth_target = coauth.get("targetCommand") if isinstance(coauth, dict) else None
    if coauth_target != "shell.titlebar.autosave":
        problems.append(
            f"DISPLACED_FALLBACKS['word.statusbar.left.coauthoring-mode']: must target 'shell.titlebar.autosave', got {coauth_target!r}"
        )

    for term in ("22 px", "1482", "1441", "10", "500", "Alt+Q", "Ctrl+K", "D03 T01 §13", "D02 T01 §39", "§8", "§12"):
        if term not in chapter:
            problems.append(f"design/SPEC.md Status bar chapter: missing required term {term!r}")

    # 5. Verify dynamic status bar layout at 1920px (matching captured x=1441) and narrow widths (800px, 600px).
    for width in (1920, 800, 600):
        layout = compute_statusbar_layout(width, statusbar_records, tokens_data=tokens_data)
        ordered = sorted(layout["items"].items(), key=lambda kv: kv[1].x)
        for (id_a, rect_a), (id_b, rect_b) in zip(ordered, ordered[1:]):
            if rect_a.x + rect_a.width > rect_b.x:
                problems.append(
                    f"compute_statusbar_layout({width}): overlap between {id_a} ({rect_a}) and {id_b} ({rect_b})"
                )
        if width == 1920:
            if layout["displaced"]:
                problems.append(f"compute_statusbar_layout(1920): unexpected displaced items {layout['displaced']}")
            ds_rect = layout["items"].get("word.statusbar.right.display-settings")
            if ds_rect is None or ds_rect.x != 1441:
                problems.append(f"compute_statusbar_layout(1920): display-settings x={ds_rect.x if ds_rect else None} != 1441")
        if width == 600 and not layout["displaced"]:
            problems.append("compute_statusbar_layout(600): expected overflow displacement at narrow width")

    return problems
