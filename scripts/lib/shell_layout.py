# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Shell layout geometry, preference/state contracts and SPEC/SVG validator (D02 T02 §3)."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
from typing import Callable
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
CHROME_PATH = ROOT / "design" / "inventory" / "shell" / "chrome.json"
PANES_PATH = ROOT / "design" / "inventory" / "word" / "panes.json"
TOKENS_PATH = ROOT / "design" / "tokens" / "tokens.json"
SPEC_PATH = ROOT / "design" / "SPEC.md"
SVG_PATH = ROOT / "design" / "spec" / "shell-regions.svg"

MIN_PANE_WIDTH = 211
DEFAULT_PANE_WIDTH = 320
MIN_DOCUMENT_WIDTH = 360
RIBBON_MODES = ("always-show-ribbon", "show-tabs-only", "full-screen-mode")
QAT_PLACEMENTS = ("above", "below")
PRESENCE_STATES = ("alone", "collaborating", "disconnected")
MESSAGE_SEVERITY = {"protected-view": 4, "error": 3, "warning": 2, "information": 1}

# Expected SVG 1:2 scaled geometry (x, y, width, height) for each shell region in shell-regions.svg.
# Note: documentArea and taskPaneDock are shown with the conditional 32px (16px scaled) messageBar active.
REQUIRED_SVG_REGIONS = {
    "region-titlebar": ("shell.region.titlebar", "size.titlebarHeight", 48, (0, 0, 960, 24)),
    "region-tabrow": ("shell.region.tabrow", "size.tabRowHeight", 30, (0, 24, 960, 15)),
    "region-ribbon": ("shell.region.ribbon", "size.ribbonAreaHeight", 100, (0, 39, 960, 50)),
    "region-messageBar": ("shell.region.messageBar", "size.messageBarHeight", 32, (0, 89, 960, 16)),
    "region-documentArea": ("shell.region.documentArea", None, 832, (0, 105, 800, 400)),
    "region-taskPaneDock": ("shell.region.taskPaneDock", "size.taskPaneDefaultWidth", 832, (800, 105, 160, 400)),
    "region-statusbar": ("shell.region.statusbar", "size.statusbarHeight", 22, (0, 505, 960, 11)),
}

_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b")
_CSS_VAR_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;\s*/\*\s*token:\s*([A-Za-z0-9._-]+)\s*\*/")


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int


def _size_px(tokens_data: dict | None, key: str, fallback: int) -> int:
    if not tokens_data:
        return fallback
    node = tokens_data.get("size", {}).get(key, {})
    val = node.get("$value")
    if isinstance(val, dict) and isinstance(val.get("value"), (int, float)):
        return int(val["value"])
    if isinstance(val, str) and val.startswith("{spacing.") and val.endswith("}"):
        sp_key = val[len("{spacing."):-1]
        sp_node = tokens_data.get("spacing", {}).get(sp_key, {}).get("$value", {})
        if isinstance(sp_node, dict) and isinstance(sp_node.get("value"), (int, float)):
            return int(sp_node["value"])
    return fallback


def _resolve_color_token_hex(tokens_data: dict, dotted_path: str, _seen: set[str] | None = None) -> str | None:
    """Resolve a dotted color token path in DTCG tokens.json to its lowercase #rrggbb hex string."""
    seen = set() if _seen is None else _seen
    if dotted_path in seen:
        return None
    seen.add(dotted_path)
    cur: object = tokens_data
    for part in dotted_path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    if not isinstance(cur, dict) or "$value" not in cur:
        return None
    val = cur["$value"]
    if isinstance(val, dict) and isinstance(val.get("hex"), str):
        return val["hex"].lower()
    if isinstance(val, str):
        if val.startswith("{") and val.endswith("}"):
            return _resolve_color_token_hex(tokens_data, val[1:-1], seen)
        if _HEX_RE.fullmatch(val):
            return val.lower()
    return None


def _has_exact_id(text: str, identifier: str) -> bool:
    """Return True only when identifier appears as an exact token, not as a prefix of a longer id."""
    return re.search(rf"(?<![A-Za-z0-9._-]){re.escape(identifier)}(?![A-Za-z0-9._-])", text) is not None


def compute_shell_layout(
    window_w: int,
    window_h: int,
    *,
    ribbon_mode: str = "always-show-ribbon",
    qat_placement: str = "above",
    qat_visible: bool = True,
    message_bar_visible: bool = False,
    left_pane_open: bool = False,
    right_pane_open: bool = False,
    left_pane_width: int = 0,
    right_pane_width: int = 0,
    bottom_pane_height: int = 0,
    tokens_data: dict | None = None,
) -> dict:
    """Compute non-overlapping shell region rectangles for any window size and conditional overlay state."""
    if ribbon_mode not in RIBBON_MODES:
        raise ValueError(f"unknown ribbon_mode {ribbon_mode!r}")
    if qat_placement not in QAT_PLACEMENTS:
        raise ValueError(f"unknown qat_placement {qat_placement!r}")
    tb_h = _size_px(tokens_data, "titlebarHeight", 48)
    tr_h = _size_px(tokens_data, "tabRowHeight", 30)
    rb_h = _size_px(tokens_data, "ribbonAreaHeight", 100)
    mb_h = _size_px(tokens_data, "messageBarHeight", 32)
    sb_h = _size_px(tokens_data, "statusbarHeight", 22)
    default_pane_w = _size_px(tokens_data, "taskPaneDefaultWidth", DEFAULT_PANE_WIDTH)
    qat_below_h = 30 if (qat_visible and qat_placement == "below" and ribbon_mode != "full-screen-mode") else 0

    if left_pane_open and left_pane_width <= 0:
        left_pane_width = default_pane_w
    if right_pane_open and right_pane_width <= 0:
        right_pane_width = default_pane_w

    regions: dict[str, Rect] = {}
    y = 0
    if ribbon_mode != "full-screen-mode":
        regions["titlebar"] = Rect(0, y, window_w, tb_h)
        y += tb_h
        regions["tabrow"] = Rect(0, y, window_w, tr_h)
        y += tr_h
        if ribbon_mode == "always-show-ribbon":
            regions["ribbon"] = Rect(0, y, window_w, rb_h)
            y += rb_h
        if qat_below_h:
            regions["qatBelow"] = Rect(0, y, window_w, qat_below_h)
            y += qat_below_h
    if message_bar_visible:
        regions["messageBar"] = Rect(0, y, window_w, mb_h)
        y += mb_h

    status_y = max(y, window_h - sb_h)
    regions["statusbar"] = Rect(0, status_y, window_w, sb_h)
    workspace_h = max(0, status_y - y)

    # Task pane width clamping and two-pane competition rule protecting MIN_DOCUMENT_WIDTH (360px).
    lw = max(MIN_PANE_WIDTH, left_pane_width) if left_pane_width > 0 else 0
    rw = max(MIN_PANE_WIDTH, right_pane_width) if right_pane_width > 0 else 0
    stacked_panes: list[str] = []

    avail_for_panes = max(0, window_w - MIN_DOCUMENT_WIDTH)
    if lw + rw > avail_for_panes:
        if lw > 0 and rw > 0:
            if avail_for_panes >= 2 * MIN_PANE_WIDTH:
                # Clamp both panes proportionally while strictly preserving lw >= MIN_PANE_WIDTH,
                # rw >= MIN_PANE_WIDTH, and lw + rw == avail_for_panes so documentArea stays >= 360px.
                total = lw + rw
                max_lw = avail_for_panes - MIN_PANE_WIDTH
                lw = min(max(MIN_PANE_WIDTH, int(avail_for_panes * lw / total)), max_lw)
                rw = avail_for_panes - lw
            elif avail_for_panes >= MIN_PANE_WIDTH:
                # Two panes cannot both fit alongside 360px document; keep left active and tab-stack right.
                lw = min(lw, avail_for_panes)
                rw = 0
                stacked_panes.append("right")
            else:
                lw = 0
                rw = 0
                stacked_panes.extend(["left", "right"])
        elif lw > 0:
            if avail_for_panes >= MIN_PANE_WIDTH:
                lw = avail_for_panes
            else:
                lw = 0
                stacked_panes.append("left")
        elif rw > 0:
            if avail_for_panes >= MIN_PANE_WIDTH:
                rw = avail_for_panes
            else:
                rw = 0
                stacked_panes.append("right")

    bh = min(bottom_pane_height, max(0, workspace_h - 120)) if bottom_pane_height > 0 else 0
    doc_h = max(0, workspace_h - bh)
    doc_w = max(0, window_w - lw - rw)

    if lw > 0:
        regions["leftPane"] = Rect(0, y, lw, doc_h)
    regions["documentArea"] = Rect(lw, y, doc_w, doc_h)
    if rw > 0:
        regions["rightPane"] = Rect(lw + doc_w, y, rw, doc_h)
    if bh > 0:
        regions["bottomPane"] = Rect(0, y + doc_h, window_w, bh)

    return {
        "regions": regions,
        "stackedPanes": stacked_panes,
        "searchMode": "compact-icon" if window_w < 1024 else "full-box",
    }


def resolve_titlebar_hit(x: int, y: int, doc_title: Rect, caption: Rect) -> str:
    """Resolve click target on the title bar so clickable documentTitle never collides with draggable caption."""
    if doc_title.x <= x < doc_title.x + doc_title.width and doc_title.y <= y < doc_title.y + doc_title.height:
        return "documentTitle"
    if caption.x <= x < caption.x + caption.width and caption.y <= y < caption.y + caption.height:
        return "caption"
    return "other"


def resolve_shortcut(chord: str, *, focus_scope: str = "document", search_open: bool = False) -> dict:
    """Resolve shell vs document shortcut scope: Alt+Q opens shell search, Esc returns focus, Ctrl+K stays document."""
    if chord == "Alt+Q":
        return {"owner": "shell.titlebar.search", "action": "focus-search", "searchOpen": True}
    if chord == "Escape" and search_open:
        return {"owner": "shell.titlebar.search", "action": "close-search-return-focus", "searchOpen": False}
    if chord == "Alt+Space":
        return {"owner": "shell.titlebar.systemMenu", "action": "open-system-menu", "searchOpen": search_open}
    if chord == "Ctrl+K" and focus_scope == "document":
        return {"owner": "word.command.hyperlink", "action": "insert-hyperlink", "searchOpen": search_open}
    return {"owner": focus_scope, "action": "passthrough", "searchOpen": search_open}


@dataclass
class ShellDisplayPreferences:
    ribbon_mode: str = "always-show-ribbon"
    qat_placement: str = "above"
    qat_visible: bool = True

    def hide_qat(self) -> None:
        self.qat_visible = False

    def restore_qat(self) -> None:
        self.qat_visible = True

    def save_and_reload(self, path: Path) -> "ShellDisplayPreferences":
        if self.ribbon_mode not in RIBBON_MODES or self.qat_placement not in QAT_PLACEMENTS:
            raise ValueError("invalid shell display preference")
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        raw = json.loads(path.read_text(encoding="utf-8"))
        return ShellDisplayPreferences(
            ribbon_mode=raw["ribbon_mode"],
            qat_placement=raw["qat_placement"],
            qat_visible=bool(raw["qat_visible"]),
        )


@dataclass
class SearchResultItem:
    command_id: str
    label: str
    enabled: bool = True
    disabled_reason: str = ""
    availability_check: Callable[[], tuple[bool, str]] | None = None


class SearchFlyoutModel:
    """Keyboard selection and single-Enter invocation model for shell.titlebar.search (Alt+Q)."""

    def __init__(self, prior_focus: str = "document") -> None:
        self.prior_focus = prior_focus
        self.active_focus = prior_focus
        self.is_open = False
        self.results: list[SearchResultItem] = []
        self.selected_index: int = -1
        self.executed: list[str] = []

    def open(self, results: list[SearchResultItem]) -> None:
        self.is_open = True
        self.active_focus = "shell.search.input"
        self.results = list(results)
        self.selected_index = 0 if self.results else -1

    def move_selection(self, delta: int) -> int:
        if not self.is_open or not self.results:
            return -1
        self.selected_index = (self.selected_index + delta) % len(self.results)
        return self.selected_index

    def activate_selected(self) -> bool:
        """One Enter keystroke invokes the selected enabled command once, closes flyout and returns focus."""
        if not self.is_open or not (0 <= self.selected_index < len(self.results)):
            return False
        item = self.results[self.selected_index]
        if item.availability_check is not None:
            item.enabled, item.disabled_reason = item.availability_check()
        if not item.enabled:
            return False
        self.executed.append(item.command_id)
        self.is_open = False
        self.active_focus = self.prior_focus
        return True

    def cancel(self) -> None:
        self.is_open = False
        self.active_focus = self.prior_focus


@dataclass
class AutoSaveModel:
    preference_enabled: bool = True
    is_cloud_backed: bool = False
    live_state: str = "unavailable"
    presence: str = "alone"
    has_failed_write: bool = False

    def evaluate_availability(self) -> tuple[bool, str]:
        if not self.is_cloud_backed:
            self.live_state = "unavailable"
            return False, "AutoSave requires a connected cloud document; save locally with Ctrl+S."
        if self.has_failed_write or self.live_state == "failed":
            # A failed save persists across availability refreshes and offline/online toggles until a write succeeds.
            self.live_state = "failed"
            return True, ""
        if self.live_state == "saving":
            return True, ""
        self.live_state = "saved" if self.preference_enabled else "off"
        return True, ""

    def begin_save(self) -> None:
        if self.is_cloud_backed:
            self.live_state = "saving"

    def record_save_success(self) -> None:
        if self.is_cloud_backed:
            self.has_failed_write = False
            self.live_state = "saved"

    def record_save_failure(self, reason: str) -> dict:
        self.has_failed_write = True
        self.live_state = "failed"
        return {"liveState": self.live_state, "titleBadge": "Save failed", "reason": reason}

    def set_presence(self, state: str) -> None:
        if state not in PRESENCE_STATES:
            raise ValueError(f"unknown presence state {state!r}")
        self.presence = state

    def presence_indicator(self) -> dict:
        if self.presence == "collaborating":
            return {"state": "collaborating", "showPeerAvatars": True, "offlineWarning": False}
        if self.presence == "disconnected":
            return {"state": "disconnected", "showPeerAvatars": False, "offlineWarning": True}
        return {"state": "alone", "showPeerAvatars": False, "offlineWarning": False}

    def title_badge(self) -> str:
        return {
            "saved": "Saved",
            "saving": "Saving...",
            "failed": "Save failed",
            "unavailable": "Local file",
            "off": "AutoSave off",
        }[self.live_state]


@dataclass
class MessageNotice:
    variant: str
    message: str
    action_label: str
    policy_blocked: bool = False


class MessageBarState:
    """Message bar priority queue and document-level Protected View safety state machine."""

    def __init__(self, *, policy_blocked: bool = False) -> None:
        self._entries: list[tuple[int, MessageNotice]] = []
        self._next_id: int = 0
        self.protected_view: bool = False
        self.policy_blocked: bool = policy_blocked
        self.last_refusal: str = ""

    @property
    def notices(self) -> list[MessageNotice]:
        return [notice for _, notice in self._entries]

    def push(self, notice: MessageNotice) -> int:
        if notice.variant not in MESSAGE_SEVERITY:
            raise ValueError(f"unknown message bar variant {notice.variant!r}")
        self._next_id += 1
        nid = self._next_id
        self._entries.append((nid, notice))
        if notice.variant == "protected-view":
            self.protected_view = True
            if notice.policy_blocked:
                # Document-level policy latch: banner order or dismissal can never override a policy block.
                self.policy_blocked = True
        return nid

    def _active_entry(self) -> tuple[int, MessageNotice] | None:
        if not self._entries:
            return None
        return max(self._entries, key=lambda pair: MESSAGE_SEVERITY[pair[1].variant])

    def active(self) -> MessageNotice | None:
        entry = self._active_entry()
        return None if entry is None else entry[1]

    def active_id(self) -> int | None:
        entry = self._active_entry()
        return None if entry is None else entry[0]

    def dismiss_active(self) -> int | None:
        """Dismiss the active banner by unique notice id; NEVER enables editing or clears policy."""
        entry = self._active_entry()
        if entry is None:
            return None
        self._entries = [pair for pair in self._entries if pair[0] != entry[0]]
        return entry[0]

    def enable_editing(self) -> bool:
        """Document-level Enable Editing action shared by the Message Bar button and Backstage Info."""
        if not self.protected_view:
            return True
        if self.policy_blocked:
            self.last_refusal = "Editing is blocked by security policy; document remains in Protected View."
            return False
        self.protected_view = False
        self._entries = [pair for pair in self._entries if pair[1].variant != "protected-view"]
        return True

    def invoke_primary_action(
        self,
        notice_id: int,
        *,
        action_succeeded: bool = True,
        cancelled: bool = False,
    ) -> bool:
        """Deliver a primary-action outcome strictly to its originating notice_id; cancel/failure never mutates state."""
        if cancelled or not action_succeeded:
            return False
        entry = next((pair for pair in self._entries if pair[0] == notice_id), None)
        if entry is None:
            return False
        if entry[1].variant == "protected-view":
            return self.enable_editing()
        self._entries = [pair for pair in self._entries if pair[0] != notice_id]
        return True


def validate_shell_spec(
    spec_text: str,
    svg_text: str,
    chrome_records: list,
    tokens_data: dict,
    panes_records: list,
) -> list[str]:
    """Validate design/SPEC.md Shell chapter and design/spec/shell-regions.svg against chrome.json, tokens and panes."""
    problems: list[str] = []
    if "\n## Shell\n" not in spec_text and not spec_text.startswith("## Shell\n"):
        return ["design/SPEC.md: missing '## Shell' chapter heading"]
    shell_chapter = spec_text.split("## Shell", 1)[1]
    next_h2 = re.search(r"\n## (?!#)", shell_chapter)
    if next_h2:
        shell_chapter = shell_chapter[:next_h2.start()]

    # 1. Every record in design/inventory/shell/chrome.json (all 96 shell.* AND all 178 per-app overrides)
    # must be cited by exact token boundary (never matched merely as a prefix of a child ID).
    all_chrome_ids = sorted({r["id"] for r in chrome_records if isinstance(r, dict) and isinstance(r.get("id"), str)})
    for cid in all_chrome_ids:
        if not _has_exact_id(shell_chapter, cid):
            problems.append(f"design/SPEC.md Shell chapter: missing exact citation for {cid}")

    # 2. All six apps plus distinct Outlook Explorer and Outlook Compose variants must be documented.
    for variant in ("Write", "Grid", "Stage", "Flow", "Plan", "Outlook Explorer", "Outlook Compose", "unmeasured"):
        if variant not in shell_chapter:
            problems.append(f"design/SPEC.md Shell chapter: missing app/window variant coverage for {variant!r}")

    # 3. Required behavioural contracts, forced-colours distinctions and tokens must be documented.
    required_terms = (
        "Alt+Q", "Ctrl+K", "word.command.hyperlink", "Alt+Space",
        "size.titlebarHeight", "size.tabRowHeight", "size.ribbonAreaHeight",
        "size.messageBarHeight", "size.statusbarHeight", "size.taskPaneDefaultWidth",
        "infoBgLight", "warningBgLight", "errorBgLight",
        "Protected View", "Enable Editing", "D02 T01 §32", "D03 T01 §13",
        "360 px", "211 px", "320 px", "350 px",
        "saving", "failed", "unavailable", "collaborating", "disconnected",
        "ShieldLock", "WarningTriangle", "ErrorCircle", "InfoCircle",
        "Highlight", "ButtonBorder", "CanvasText",
    )
    for term in required_terms:
        if term not in shell_chapter:
            problems.append(f"design/SPEC.md Shell chapter: missing required contract term {term!r}")

    # 4. Word pane widths from design/inventory/word/panes.json must be cited by exact token boundary.
    for rec in panes_records:
        if isinstance(rec, dict) and rec.get("kind") == "pane" and isinstance(rec.get("bounds"), dict):
            pid = rec["id"]
            if not _has_exact_id(shell_chapter, pid):
                problems.append(f"design/SPEC.md Shell chapter: missing exact Word pane citation {pid}")

    # 5. Validate design/spec/shell-regions.svg structure, token-backed CSS variables, <rect> geometry and labels.
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return problems + [f"design/spec/shell-regions.svg: invalid XML: {exc}"]

    # 5a. Ensure zero raw #RRGGBB attributes on SVG elements and every CSS custom property matches tokens.json.
    style_text = ""
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "style":
            style_text += el.text or ""
            continue
        for attr_name, attr_val in el.attrib.items():
            if _HEX_RE.search(attr_val):
                problems.append(
                    f"design/spec/shell-regions.svg: raw hex literal in <{tag} {attr_name}={attr_val!r}>; use var(--...)"
                )
    css_vars = _CSS_VAR_RE.findall(style_text)
    if not css_vars:
        problems.append("design/spec/shell-regions.svg: missing token-bound CSS custom properties in <style>")
    for var_name, hex_val, tok_path in css_vars:
        resolved = _resolve_color_token_hex(tokens_data, tok_path)
        if resolved is None:
            problems.append(f"design/spec/shell-regions.svg: CSS var {var_name} cites unknown token {tok_path!r}")
        elif resolved != hex_val.lower():
            problems.append(
                f"design/spec/shell-regions.svg: CSS var {var_name} hex {hex_val.lower()} != tokens.json {tok_path} ({resolved})"
            )

    # 5b. Validate each required region group, its <rect> coordinates/dimensions, text label and token binding.
    by_id = {el.attrib.get("id"): el for el in root.iter() if el.attrib.get("id")}
    chrome_by_id = {r["id"]: r for r in chrome_records if isinstance(r, dict) and isinstance(r.get("id"), str)}
    for svg_id, (inv_id, tok_name, exp_h, exp_rect) in REQUIRED_SVG_REGIONS.items():
        if svg_id not in by_id:
            problems.append(f"design/spec/shell-regions.svg: missing region group id={svg_id!r}")
            continue
        el = by_id[svg_id]
        if el.attrib.get("data-inventory-id") != inv_id:
            problems.append(f"design/spec/shell-regions.svg: {svg_id} must cite data-inventory-id={inv_id!r}")
        if tok_name and el.attrib.get("data-token") != tok_name:
            problems.append(f"design/spec/shell-regions.svg: {svg_id} must bind data-token={tok_name!r}")
        rec = chrome_by_id.get(inv_id, {})
        actual_h = rec.get("bounds", {}).get("height")
        if actual_h != exp_h or el.attrib.get("data-height-px") != str(exp_h):
            problems.append(
                f"design/spec/shell-regions.svg: {svg_id} height mismatch (expected {exp_h}, got {el.attrib.get('data-height-px')!r})"
            )
        rects = [c for c in el if c.tag.split("}")[-1] == "rect"]
        if not rects:
            problems.append(f"design/spec/shell-regions.svg: {svg_id} missing <rect> geometry")
        else:
            r = rects[0]
            try:
                got_rect = (int(r.attrib["x"]), int(r.attrib["y"]), int(r.attrib["width"]), int(r.attrib["height"]))
            except (KeyError, ValueError):
                problems.append(f"design/spec/shell-regions.svg: {svg_id} <rect> has invalid x/y/width/height")
            else:
                if got_rect != exp_rect:
                    problems.append(
                        f"design/spec/shell-regions.svg: {svg_id} <rect> {got_rect} does not match expected 1:2 geometry {exp_rect}"
                    )
        text_joined = " ".join(t.text or "" for t in el.iter() if t.tag.endswith("text"))
        if f"{exp_h} px" not in text_joined:
            problems.append(f"design/spec/shell-regions.svg: {svg_id} text label must display '{exp_h} px'")
        if tok_name:
            tok_key = tok_name.split(".", 1)[1]
            tok_px = _size_px(tokens_data, tok_key, -1)
            expected_dim = rec.get("bounds", {}).get("width" if "Width" in tok_key else "height")
            if tok_px != expected_dim:
                problems.append(f"tokens.json {tok_name}: {tok_px}px does not match {inv_id} ({expected_dim}px)")

    # 6. Verify dynamic layout rectangles at reference (1920x1032) and narrow (1024x768, 800x600) window sizes.
    fhd_base = compute_shell_layout(1920, 1032, tokens_data=tokens_data)
    fhd_bar = compute_shell_layout(1920, 1032, message_bar_visible=True, tokens_data=tokens_data)
    fhd_restored = compute_shell_layout(1920, 1032, message_bar_visible=False, tokens_data=tokens_data)
    if fhd_base["regions"]["documentArea"] != Rect(0, 178, 1920, 832):
        problems.append(f"compute_shell_layout(1920, 1032): unexpected documentArea {fhd_base['regions']['documentArea']}")
    if fhd_bar["regions"]["documentArea"] != Rect(0, 210, 1920, 800):
        problems.append(f"compute_shell_layout(1920, 1032, message_bar): unexpected documentArea {fhd_bar['regions']['documentArea']}")
    if fhd_restored["regions"]["documentArea"] != fhd_base["regions"]["documentArea"]:
        problems.append("compute_shell_layout: dismissing message bar did not restore unobstructed documentArea")
    fhd_dock = compute_shell_layout(1920, 1032, right_pane_open=True, tokens_data=tokens_data)
    exp_dock_w = _size_px(tokens_data, "taskPaneDefaultWidth", DEFAULT_PANE_WIDTH)
    if fhd_dock["regions"]["rightPane"].width != exp_dock_w:
        problems.append(
            f"compute_shell_layout: opened rightPane width {fhd_dock['regions']['rightPane'].width} != token {exp_dock_w}"
        )
    narrow_1024 = compute_shell_layout(1024, 768, left_pane_width=350, right_pane_width=211, tokens_data=tokens_data)
    if (
        narrow_1024["regions"].get("leftPane") != Rect(0, 178, 350, 568)
        or narrow_1024["regions"].get("documentArea") != Rect(350, 178, 463, 568)
        or narrow_1024["regions"].get("rightPane") != Rect(813, 178, 211, 568)
        or narrow_1024["regions"].get("statusbar") != Rect(0, 746, 1024, 22)
    ):
        problems.append(f"compute_shell_layout(1024, 768): unexpected narrow rectangles {narrow_1024['regions']}")
    narrow_800 = compute_shell_layout(800, 600, left_pane_width=350, right_pane_width=211, tokens_data=tokens_data)
    if (
        narrow_800["regions"].get("leftPane") != Rect(0, 178, 229, 400)
        or narrow_800["regions"].get("documentArea") != Rect(229, 178, 360, 400)
        or narrow_800["regions"].get("rightPane") != Rect(589, 178, 211, 400)
        or narrow_800["regions"].get("statusbar") != Rect(0, 578, 800, 22)
    ):
        problems.append(f"compute_shell_layout(800, 600): unexpected narrow rectangles {narrow_800['regions']}")
    if narrow_800["searchMode"] != "compact-icon":
        problems.append("compute_shell_layout(800, 600): expected compact-icon searchMode")

    return problems
