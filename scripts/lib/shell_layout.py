# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Shell layout geometry, preference/state contracts and SPEC/SVG validator (D02 T02 §3)."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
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
MESSAGE_SEVERITY = {"protected-view": 4, "error": 3, "warning": 2, "information": 1}

REQUIRED_SVG_REGIONS = {
    "region-titlebar": ("shell.region.titlebar", "size.titlebarHeight", 48),
    "region-tabrow": ("shell.region.tabrow", "size.tabRowHeight", 30),
    "region-ribbon": ("shell.region.ribbon", "size.ribbonAreaHeight", 100),
    "region-messageBar": ("shell.region.messageBar", "size.messageBarHeight", 32),
    "region-documentArea": ("shell.region.documentArea", None, 832),
    "region-taskPaneDock": ("shell.region.taskPaneDock", "size.taskPaneDefaultWidth", 832),
    "region-statusbar": ("shell.region.statusbar", "size.statusbarHeight", 22),
}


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


def compute_shell_layout(
    window_w: int,
    window_h: int,
    *,
    ribbon_mode: str = "always-show-ribbon",
    qat_placement: str = "above",
    qat_visible: bool = True,
    message_bar_visible: bool = False,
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
    qat_below_h = 30 if (qat_visible and qat_placement == "below" and ribbon_mode != "full-screen-mode") else 0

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

    if lw + rw > max(0, window_w - MIN_DOCUMENT_WIDTH):
        avail_for_panes = max(0, window_w - MIN_DOCUMENT_WIDTH)
        if lw > 0 and rw > 0:
            if avail_for_panes >= 2 * MIN_PANE_WIDTH:
                # Clamp both panes proportionally down to at least MIN_PANE_WIDTH.
                total = lw + rw
                lw = max(MIN_PANE_WIDTH, int(avail_for_panes * lw / total))
                rw = max(MIN_PANE_WIDTH, avail_for_panes - lw)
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
class AutoSaveModel:
    preference_enabled: bool = True
    is_cloud_backed: bool = False
    live_state: str = "unavailable"
    presence: str = "alone"

    def evaluate_availability(self) -> tuple[bool, str]:
        if not self.is_cloud_backed:
            self.live_state = "unavailable"
            return False, "AutoSave requires a connected cloud document; save locally with Ctrl+S."
        self.live_state = "saved" if self.preference_enabled else "off"
        return True, ""

    def record_save_failure(self, reason: str) -> dict:
        self.live_state = "failed"
        return {"liveState": self.live_state, "titleBadge": "Save failed", "reason": reason}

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
    """Message bar priority queue and Protected View safety state machine."""

    def __init__(self) -> None:
        self.notices: list[MessageNotice] = []
        self.protected_view: bool = False
        self.last_refusal: str = ""

    def push(self, notice: MessageNotice) -> None:
        if notice.variant not in MESSAGE_SEVERITY:
            raise ValueError(f"unknown message bar variant {notice.variant!r}")
        self.notices.append(notice)
        if notice.variant == "protected-view":
            self.protected_view = True

    def active(self) -> MessageNotice | None:
        if not self.notices:
            return None
        return max(self.notices, key=lambda n: MESSAGE_SEVERITY[n.variant])

    def dismiss_active(self) -> None:
        """Dismiss the active banner; dismissing Protected View NEVER enables editing."""
        cur = self.active()
        if cur is not None:
            self.notices.remove(cur)

    def invoke_primary_action(self) -> bool:
        """Run the active notice's primary action; returns True only if Protected View transitions to editable."""
        cur = self.active()
        if cur is None:
            return False
        if cur.variant == "protected-view":
            if cur.policy_blocked:
                self.last_refusal = "Editing is blocked by security policy; document remains in Protected View."
                return False
            self.protected_view = False
            self.notices.remove(cur)
            return True
        self.notices.remove(cur)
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

    # 1. Every single shell.* record in design/inventory/shell/chrome.json (96 records) must be cited.
    shell_ids = sorted({r["id"] for r in chrome_records if isinstance(r, dict) and r.get("app") == "shell" and r.get("id", "").startswith("shell.")})
    for sid in shell_ids:
        if sid not in shell_chapter:
            problems.append(f"design/SPEC.md Shell chapter: missing citation for {sid}")

    # 2. All six apps plus distinct Outlook Explorer and Outlook Compose variants must be documented.
    for variant in ("Write", "Grid", "Stage", "Flow", "Plan", "Outlook Explorer", "Outlook Compose", "unmeasured"):
        if variant not in shell_chapter:
            problems.append(f"design/SPEC.md Shell chapter: missing app/window variant coverage for {variant!r}")

    # 3. Required behavioural contracts and tokens must be documented.
    required_terms = (
        "Alt+Q", "Ctrl+K", "word.command.hyperlink", "Alt+Space",
        "size.titlebarHeight", "size.tabRowHeight", "size.ribbonAreaHeight",
        "size.messageBarHeight", "size.statusbarHeight", "size.taskPaneDefaultWidth",
        "infoBgLight", "warningBgLight", "errorBgLight",
        "Protected View", "Enable Editing", "D02 T01 §32", "D03 T01 §13",
        "360 px", "211 px", "320 px", "350 px",
        "saving", "failed", "unavailable", "collaborating", "disconnected",
    )
    for term in required_terms:
        if term not in shell_chapter:
            problems.append(f"design/SPEC.md Shell chapter: missing required contract term {term!r}")

    # 4. Word pane widths from design/inventory/word/panes.json must be cited.
    for rec in panes_records:
        if isinstance(rec, dict) and rec.get("kind") == "pane" and isinstance(rec.get("bounds"), dict):
            pid = rec["id"]
            if pid not in shell_chapter:
                problems.append(f"design/SPEC.md Shell chapter: missing Word pane citation {pid}")

    # 5. Validate design/spec/shell-regions.svg structure, region ids, heights and token bindings.
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return problems + [f"design/spec/shell-regions.svg: invalid XML: {exc}"]
    by_id = {el.attrib.get("id"): el for el in root.iter() if el.attrib.get("id")}
    chrome_by_id = {r["id"]: r for r in chrome_records if isinstance(r, dict) and isinstance(r.get("id"), str)}
    for svg_id, (inv_id, tok_name, exp_h) in REQUIRED_SVG_REGIONS.items():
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
            problems.append(f"design/spec/shell-regions.svg: {svg_id} height mismatch (expected {exp_h}, got {el.attrib.get('data-height-px')!r})")
        text_joined = " ".join(t.text or "" for t in el.iter() if t.tag.endswith("text"))
        if f"{exp_h} px" not in text_joined:
            problems.append(f"design/spec/shell-regions.svg: {svg_id} text label must display '{exp_h} px'")
        if tok_name:
            tok_key = tok_name.split(".", 1)[1]
            tok_px = _size_px(tokens_data, tok_key, -1)
            expected_dim = rec.get("bounds", {}).get("width" if "Width" in tok_key else "height")
            if tok_px != expected_dim:
                problems.append(f"tokens.json {tok_name}: {tok_px}px does not match {inv_id} ({expected_dim}px)")

    return problems
