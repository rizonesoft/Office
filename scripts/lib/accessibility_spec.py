# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Accessibility Chapter validator and behavioral reference models (D02 T02 §13)."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import design_tokens
import ribbon_spec
import shell_layout

DEFAULT_SPEC = ROOT / "design" / "SPEC.md"
DEFAULT_SCHEMA = ROOT / "design" / "inventory" / "schema.json"
DEFAULT_TOKENS = ROOT / "design" / "tokens" / "tokens.json"
DEFAULT_WORD_SHORTCUTS = ROOT / "design" / "inventory" / "word" / "shortcuts.json"

WCAG_22_AA_CRITERIA: tuple[str, ...] = (
    "1.1.1", "1.3.1", "1.4.1", "1.4.3", "1.4.4", "1.4.10", "1.4.11", "1.4.12", "1.4.13",
    "2.1.1", "2.1.2", "2.1.4", "2.4.3", "2.4.6", "2.4.7", "2.4.11", "2.5.3", "2.5.8",
    "3.2.1", "3.2.2", "3.3.1", "3.3.2", "4.1.2", "4.1.3",
)

# Scope precedence (highest first) when resolving a chord against design/inventory/word/shortcuts.json.
SCOPE_PRECEDENCE: tuple[str, ...] = (
    "dialog", "ime", "task-pane", "ribbon", "table",
    "print-preview", "read-mode", "outline", "document", "shell",
)

# Reserved OS / shell-navigation chords that user remapping refuses to overwrite.
RESERVED_CHORDS: frozenset[str] = frozenset({
    "Alt+F4", "Alt+Space", "F6", "Shift+F6", "Alt+Q",
})

# Complete 22-type UIA ControlType, UIA Pattern, strictly valid WAI-ARIA role, exact ARIA column tokens, and name contract.
CONTROL_ACCESSIBILITY_MAP: dict[str, dict[str, object]] = {
    "button": {"uia": "Button", "patterns": ("Invoke",), "aria": "button", "ariaTokens": ("button", "aria-disabled"), "name": "visible label or aria-label", "decorative": False},
    "splitButton": {"uia": "SplitButton", "patterns": ("Invoke", "ExpandCollapse"), "aria": "button", "ariaTokens": ("button", "button"), "name": "primary label; chevron '<label> options'", "decorative": False},
    "dropdown": {"uia": "ComboBox", "patterns": ("ExpandCollapse", "Selection"), "aria": "combobox", "ariaTokens": ("combobox", "aria-expanded"), "name": "visible label or associated label", "decorative": False},
    "gallery": {"uia": "List", "patterns": ("Selection", "ExpandCollapse", "Scroll"), "aria": "listbox", "ariaTokens": ("listbox", "aria-expanded"), "name": "group/gallery label", "decorative": False},
    "galleryItem": {"uia": "ListItem", "patterns": ("SelectionItem", "Invoke"), "aria": "option", "ariaTokens": ("option", "aria-selected"), "name": "item label", "decorative": False},
    "comboBox": {"uia": "ComboBox", "patterns": ("Value", "ExpandCollapse"), "aria": "combobox", "ariaTokens": ("combobox", "aria-expanded"), "name": "associated label", "decorative": False},
    "checkBox": {"uia": "CheckBox", "patterns": ("Toggle",), "aria": "checkbox", "ariaTokens": ("checkbox", "aria-checked"), "name": "visible label", "decorative": False},
    "radioButton": {"uia": "RadioButton", "patterns": ("SelectionItem",), "aria": "radio", "ariaTokens": ("radio", "aria-checked"), "name": "visible label", "decorative": False},
    "toggleButton": {"uia": "Button", "patterns": ("Toggle",), "aria": "button", "ariaTokens": ("button", "aria-pressed"), "name": "visible label or tooltip", "decorative": False},
    "spinner": {"uia": "Spinner", "patterns": ("RangeValue", "Value"), "aria": "spinbutton", "ariaTokens": ("spinbutton", "aria-valuenow"), "name": "associated label", "decorative": False},
    "dialogLauncher": {"uia": "Button", "patterns": ("Invoke",), "aria": "button", "ariaTokens": ("button", "aria-haspopup"), "name": "explicit aria-label ('<Group> Settings')", "decorative": False},
    "menu": {"uia": "MenuItem", "patterns": ("ExpandCollapse",), "aria": "menuitem", "ariaTokens": ("menuitem", "aria-haspopup"), "name": "visible label", "decorative": False},
    "dynamicMenu": {"uia": "MenuItem", "patterns": ("ExpandCollapse",), "aria": "menuitem", "ariaTokens": ("menuitem", "aria-haspopup"), "name": "visible label", "decorative": False},
    "colorPicker": {"uia": "SplitButton", "patterns": ("Invoke", "ExpandCollapse"), "aria": "button", "ariaTokens": ("button",), "name": "label + active colour name", "decorative": False},
    "editBox": {"uia": "Edit", "patterns": ("Value", "Text"), "aria": "textbox", "ariaTokens": ("textbox", "aria-readonly"), "name": "associated label", "decorative": False},
    "label": {"uia": "Text", "patterns": (), "aria": "none", "ariaTokens": ("none", "label"), "name": "text content", "decorative": False},
    "separator": {"uia": "Separator", "patterns": (), "aria": "separator", "ariaTokens": ("separator", "aria-hidden"), "name": "none (decorative)", "decorative": True},
    "box": {"uia": "Group", "patterns": (), "aria": "group", "ariaTokens": ("group",), "name": "container label or none", "decorative": True},
    "buttonGroup": {"uia": "Group", "patterns": (), "aria": "group", "ariaTokens": ("group",), "name": "cluster label", "decorative": False},
    "listBox": {"uia": "List", "patterns": ("Selection", "Scroll"), "aria": "listbox", "ariaTokens": ("listbox", "aria-selected"), "name": "associated label", "decorative": False},
    "slider": {"uia": "Slider", "patterns": ("RangeValue",), "aria": "slider", "ariaTokens": ("slider", "aria-valuenow"), "name": "visible label + percentage", "decorative": False},
    "tab": {"uia": "TabItem", "patterns": ("SelectionItem",), "aria": "tab", "ariaTokens": ("tab", "aria-selected"), "name": "tab label", "decorative": False},
}


def _atomic_write_json(path: Path, payload: dict) -> None:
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


# ---------------------------------------------------------------------------
# 1. Accessibility tree snapshot builder (UIA + ARIA)
# ---------------------------------------------------------------------------

def build_accessible_node(
    control_type: str,
    *,
    control_id: str,
    label: str,
    enabled: bool = True,
    disabled_reason: str = "",
    pressed: bool | None = None,
    checked: bool | None = None,
    selected: bool | None = None,
    expanded: bool | None = None,
    value_now: float | None = None,
    value_min: float | None = None,
    value_max: float | None = None,
    decorative: bool = False,
) -> dict[str, object]:
    """Produce a deterministic UIA + ARIA accessibility-tree node for a control."""
    spec = CONTROL_ACCESSIBILITY_MAP[control_type]
    if decorative or control_type == "separator":
        return {
            "id": control_id,
            "controlType": control_type,
            "uiaControlType": spec["uia"],
            "isControlElement": False,
            "ariaHidden": True,
            "name": "",
        }
    if not label.strip():
        raise ValueError(f"Interactive control {control_id!r} ({control_type}) requires a non-empty accessible name")
    if not enabled and not disabled_reason.strip():
        raise ValueError(f"Disabled interactive control {control_id!r} ({control_type}) requires a non-empty disabled_reason")
    node: dict[str, object] = {
        "id": control_id,
        "controlType": control_type,
        "uiaControlType": spec["uia"],
        "uiaPatterns": list(spec["patterns"]),
        "ariaRole": spec["aria"],
        "name": label.strip(),
        "isControlElement": True,
        "ariaHidden": False,
        "ariaDisabled": not enabled,
    }
    if not enabled:
        node["ariaDescribedBy"] = f"{control_id}.disabled-reason"
        node["disabledReason"] = disabled_reason.strip()
    if control_type == "splitButton":
        node["children"] = [
            {"ariaRole": "button", "name": label.strip(), "uiaControlType": "Button"},
            {"ariaRole": "button", "name": f"{label.strip()} options", "ariaHasPopup": "menu",
             "ariaExpanded": bool(expanded), "uiaControlType": "Button"},
        ]
    elif control_type == "colorPicker":
        node["ariaHasPopup"] = "grid"
        node["children"] = [
            {"ariaRole": "button", "name": label.strip(), "uiaControlType": "Button"},
            {"ariaRole": "button", "name": f"{label.strip()} palette", "ariaHasPopup": "grid",
             "ariaExpanded": bool(expanded), "uiaControlType": "Button"},
            {"ariaRole": "grid", "name": f"{label.strip()} swatches", "ariaHidden": not bool(expanded),
             "uiaControlType": "DataGrid"},
        ]
    if pressed is not None:
        node["ariaPressed"] = bool(pressed)
    if checked is not None:
        node["ariaChecked"] = bool(checked)
    if selected is not None:
        node["ariaSelected"] = bool(selected)
    if expanded is not None:
        node["ariaExpanded"] = bool(expanded)
    if value_now is not None:
        node["ariaValueNow"] = value_now
        if value_min is not None:
            node["ariaValueMin"] = value_min
        if value_max is not None:
            node["ariaValueMax"] = value_max
    return node


# ---------------------------------------------------------------------------
# 2. F6 / Shift+F6 region cycling and focus restoration model
# ---------------------------------------------------------------------------

@dataclass
class FocusCycleModel:
    """Models F6 / Shift+F6 region cycling, intra-region Tab/Arrow movement, and focus restoration."""

    ribbon_visible: bool = True
    message_bar_open: bool = False
    open_panes: list[str] = field(default_factory=list)
    active_region: str = "shell.region.documentArea"
    active_element: str = "document.caret"
    _overlay_stack: list[tuple[str, bool, str, str]] = field(default_factory=list)  # (id, modal, prior_region, prior_el)
    _region_items: dict[str, tuple[str, ...]] = field(default_factory=lambda: {
        "shell.region.documentArea": ("document.caret",),
        "shell.region.statusbar": ("word.statusbar.left.page-number", "word.statusbar.right.print-layout", "word.statusbar.right.zoom"),
        "shell.region.ribbon": ("word.home.clipboard.paste", "word.home.font.bold", "word.home.styles.styles"),
        "shell.region.messageBar": ("shell.messageBar.primaryAction", "shell.messageBar.dismiss"),
        "word.panes.navigation": ("word.panes.navigation.headings", "word.panes.navigation.pages"),
    })

    def active_cycle(self) -> tuple[str, ...]:
        """Exact F6 region cycle for Write: document -> statusbar -> ribbon -> [messageBar] -> [open panes...]."""
        cycle = ["shell.region.documentArea", "shell.region.statusbar"]
        if self.ribbon_visible:
            cycle.append("shell.region.ribbon")
        if self.message_bar_open:
            cycle.append("shell.region.messageBar")
        cycle.extend(self.open_panes)
        return tuple(cycle)

    def press_f6(self, *, reverse: bool = False) -> str:
        # Modal overlays trap F6 inside the modal until dismissed.
        if self._overlay_stack and self._overlay_stack[-1][1]:
            return self.active_region
        cycle = self.active_cycle()
        if self.active_region not in cycle:
            self.active_region = cycle[0]
        else:
            idx = cycle.index(self.active_region)
            step = -1 if reverse else 1
            self.active_region = cycle[(idx + step) % len(cycle)]
        items = self._region_items.get(self.active_region, (self.active_region,))
        self.active_element = items[0]
        return self.active_region

    def move_within_region(self, delta: int) -> str:
        items = self._region_items.get(self.active_region, (self.active_element,))
        if self.active_element not in items:
            self.active_element = items[0]
            return self.active_element
        idx = items.index(self.active_element)
        self.active_element = items[(idx + delta) % len(items)]
        return self.active_element

    def open_overlay(self, overlay_id: str, *, modal: bool = True) -> None:
        self._overlay_stack.append((overlay_id, modal, self.active_region, self.active_element))
        self.active_region = overlay_id
        self.active_element = f"{overlay_id}.first"

    def close_overlay(self) -> tuple[str, str]:
        if not self._overlay_stack:
            return self.active_region, self.active_element
        _oid, _modal, prior_region, prior_el = self._overlay_stack.pop()
        open_overlay_ids = {item[0] for item in self._overlay_stack}
        if prior_region in self.active_cycle() or prior_region in open_overlay_ids:
            self.active_region = prior_region
            self.active_element = prior_el
        else:
            self.active_region = "shell.region.documentArea"
            self.active_element = "document.caret"
        return self.active_region, self.active_element

    def close_pane(self, pane_id: str) -> None:
        if pane_id in self.open_panes:
            self.open_panes.remove(pane_id)
        if self.active_region == pane_id:
            self.active_region = "shell.region.documentArea"
            self.active_element = "document.caret"


# ---------------------------------------------------------------------------
# 3. Shortcut router and user remapping store (D02 T01 §17 + D03 T01 §13)
# ---------------------------------------------------------------------------

class ShortcutRemapStore:
    """Persists user keyboard shortcut overrides atomically via D03 T01 §13 contract."""

    def __init__(self, overrides: dict[str, dict[str, str | None]] | None = None) -> None:
        # Filter out any reserved shell chords even if tampered with on disk.
        self.overrides: dict[str, dict[str, str | None]] = {}
        for sc, chords in (overrides or {}).items():
            cleaned = {ch: tgt for ch, tgt in chords.items() if ch not in RESERVED_CHORDS}
            if cleaned:
                self.overrides[sc] = cleaned

    def assign(
        self,
        scope: str,
        chord: str,
        target: str,
        *,
        occupied_chords: set[str] | frozenset[str] = frozenset(),
        force_replace: bool = False,
    ) -> tuple[bool, str]:
        if chord in RESERVED_CHORDS:
            return False, f"Shortcut {chord!r} is reserved for shell navigation and cannot be reassigned"
        sc_over = self.overrides.get(scope, {})
        currently_occupied = (
            (chord in sc_over and sc_over[chord] is not None)
            or (chord in occupied_chords and sc_over.get(chord, "") is not None)
        )
        if currently_occupied and not force_replace:
            return False, f"Conflict: shortcut {chord!r} is already assigned in scope {scope!r}"
        self.overrides.setdefault(scope, {})[chord] = target
        return True, ""

    def remove(self, scope: str, chord: str) -> tuple[bool, str]:
        if chord in RESERVED_CHORDS:
            return False, f"Shortcut {chord!r} is reserved and cannot be removed"
        self.overrides.setdefault(scope, {})[chord] = None
        return True, ""

    def reset_all(self) -> None:
        self.overrides.clear()

    def save(self, path: Path) -> None:
        _atomic_write_json(path, {"overrides": self.overrides})

    @classmethod
    def load(cls, path: Path) -> "ShortcutRemapStore":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("overrides", {}))


class ShortcutRouter:
    """Resolves keystrokes and multi-key chords against word/shortcuts.json + ShortcutRemapStore + shell scope."""

    def __init__(self, records: list[dict], remaps: ShortcutRemapStore | None = None) -> None:
        self.remaps = remaps or ShortcutRemapStore()
        self.by_scope: dict[str, dict[str, dict]] = {}
        self.pending_prefix: str | None = None
        for rec in records:
            sc = rec.get("scope") or "document"
            ch = rec.get("shortcut")
            if ch:
                self.by_scope.setdefault(sc, {})[ch] = rec

    @classmethod
    def from_inventory(cls, path: Path = DEFAULT_WORD_SHORTCUTS, remaps: ShortcutRemapStore | None = None) -> "ShortcutRouter":
        return cls(json.loads(path.read_text(encoding="utf-8")), remaps=remaps)

    def assign_remap(self, scope: str, chord: str, target: str, *, force_replace: bool = False) -> tuple[bool, str]:
        occupied = set(self.by_scope.get(scope, {}).keys())
        return self.remaps.assign(scope, chord, target, occupied_chords=occupied, force_replace=force_replace)

    def resolve(self, chord: str, *, active_scopes: tuple[str, ...] = ("document",)) -> dict[str, object]:
        # Escape cancels an active pending chord prefix; otherwise passes through to dismiss overlay/dialog.
        if chord == "Escape":
            if self.pending_prefix is not None:
                cleared = self.pending_prefix
                self.pending_prefix = None
                return {"owner": active_scopes[0] if active_scopes else "document", "action": "cancel-chord",
                        "clearedPrefix": cleared, "scope": active_scopes[0] if active_scopes else "document", "source": "builtin"}
            return {"owner": active_scopes[0] if active_scopes else "document", "action": "dismiss-overlay",
                    "scope": active_scopes[0] if active_scopes else "document", "source": "builtin"}

        # Shell Alt+Q always opens shell search regardless of document focus; reserved chords never remap.
        if chord == "Alt+Q" and self.pending_prefix is None:
            return {"owner": "shell.titlebar.search", "action": "focus-search", "scope": "shell", "source": "shell"}

        combined = f"{self.pending_prefix}, {chord}" if self.pending_prefix is not None else chord
        ordered = [s for s in SCOPE_PRECEDENCE if s in active_scopes]

        # Check exact match across ordered active scopes (ignoring any tampered override on RESERVED_CHORDS).
        for sc in ordered:
            sc_overrides = self.remaps.overrides.get(sc, {})
            if combined not in RESERVED_CHORDS and combined in sc_overrides:
                self.pending_prefix = None
                override_target = sc_overrides[combined]
                if override_target is None:
                    return {"owner": None, "action": "unbound", "scope": sc, "source": "user-removed"}
                return {"owner": override_target, "action": "invoke", "scope": sc, "source": "user-remap"}
            rec = self.by_scope.get(sc, {}).get(combined)
            if rec is not None:
                self.pending_prefix = None
                target = rec.get("target") or rec["id"]
                return {"owner": target, "action": "invoke", "scope": sc, "source": "inventory", "recordId": rec["id"]}

        # Check whether combined is a prefix of a multi-key chord (e.g. "Alt" -> "Alt, H") in active scopes.
        prefix_token = combined + ", "
        for sc in ordered:
            all_chords = set(self.by_scope.get(sc, {}).keys()) | set(self.remaps.overrides.get(sc, {}).keys())
            if any(ch.startswith(prefix_token) for ch in all_chords):
                self.pending_prefix = combined
                return {"owner": None, "action": "pending-chord", "prefix": combined, "scope": sc, "source": "inventory"}

        self.pending_prefix = None
        if combined == "Ctrl+K" and "document" in active_scopes:
            return {"owner": shell_layout.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"],
                    "action": "invoke", "scope": "document", "source": "shell-invariant"}
        return {"owner": None, "action": "unmatched", "scope": ordered[0] if ordered else "document", "source": "none"}


# ---------------------------------------------------------------------------
# 4. DPI / text scaling (100%, 150%, 200%) and forced-colours round-trip
# ---------------------------------------------------------------------------

def _word_ribbon_controls_by_group(ribbon_path: Path = ribbon_spec.DEFAULT_WORD_RIBBON) -> dict[str, list[dict]]:
    records = json.loads(ribbon_path.read_text(encoding="utf-8"))
    by_group: dict[str, list[dict]] = {}
    for rec in records:
        if rec.get("kind") == "control" and rec.get("parent") and rec.get("disposition", "build") != "excluded":
            by_group.setdefault(rec["parent"], []).append(rec)
    for ctrls in by_group.values():
        ctrls.sort(key=lambda r: r.get("order", 0))
    return by_group


@lru_cache(maxsize=4)
def _load_ttf_advances(font_path: Path) -> tuple[int, dict[int, int], int]:
    """Parse head/hhea/cmap(format 4)/hmtx from a TrueType font into (upm, codepoint->advance, fallback_adv)."""
    raw = font_path.read_bytes()
    _, num_tables = struct.unpack(">IH", raw[:6])
    tables: dict[str, tuple[int, int]] = {}
    for i in range(num_tables):
        off = 12 + i * 16
        tag = raw[off:off + 4].decode("ascii", errors="replace")
        t_off, t_len = struct.unpack(">II", raw[off + 8:off + 16])
        tables[tag] = (t_off, t_len)
    upm = struct.unpack(">H", raw[tables["head"][0] + 18:tables["head"][0] + 20])[0]
    num_hmetrics = struct.unpack(">H", raw[tables["hhea"][0] + 34:tables["hhea"][0] + 36])[0]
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
        raise ValueError(f"{font_path}: no format-4 Unicode cmap subtable")
    seg_count = struct.unpack(">H", raw[sub_off + 6:sub_off + 8])[0] // 2
    end_off = sub_off + 14
    start_off = end_off + seg_count * 2 + 2
    delta_off = start_off + seg_count * 2
    range_off = delta_off + seg_count * 2
    end_codes = struct.unpack(f">{seg_count}H", raw[end_off:end_off + seg_count * 2])
    start_codes = struct.unpack(f">{seg_count}H", raw[start_off:start_off + seg_count * 2])
    id_deltas = struct.unpack(f">{seg_count}h", raw[delta_off:delta_off + seg_count * 2])
    id_ranges = struct.unpack(f">{seg_count}H", raw[range_off:range_off + seg_count * 2])
    hmtx_off = tables["hmtx"][0]
    last_adv = struct.unpack(">H", raw[hmtx_off + (num_hmetrics - 1) * 4:hmtx_off + (num_hmetrics - 1) * 4 + 2])[0]

    def adv_for_gid(gid: int) -> int:
        if gid < num_hmetrics:
            return struct.unpack(">H", raw[hmtx_off + gid * 4:hmtx_off + gid * 4 + 2])[0]
        return last_adv

    cp_adv: dict[int, int] = {}
    for idx in range(seg_count):
        sc, ec = start_codes[idx], end_codes[idx]
        if sc == 0xFFFF and ec == 0xFFFF:
            break
        for cp in range(sc, ec + 1):
            if id_ranges[idx] == 0:
                gid = (cp + id_deltas[idx]) & 0xFFFF
            else:
                ptr = range_off + idx * 2 + id_ranges[idx] + (cp - sc) * 2
                raw_gid = struct.unpack(">H", raw[ptr:ptr + 2])[0]
                gid = (raw_gid + id_deltas[idx]) & 0xFFFF if raw_gid else 0
            cp_adv[cp] = adv_for_gid(gid)
    return upm, cp_adv, adv_for_gid(0)


def _measure_ttf_width_px(text: str, font_path: Path, font_size_px: float) -> float:
    upm, cp_adv, fallback = _load_ttf_advances(font_path)
    total_units = sum(cp_adv.get(ord(ch), fallback) for ch in text)
    return total_units * (font_size_px / upm)


MANDATORY_LINE_BREAKS: frozenset[str] = frozenset({
    "\n", "\r", "\v", "\f", "\u0085", "\u2028", "\u2029",
})
NON_BREAKING_SPACES: frozenset[str] = frozenset({
    "\u00A0", "\u2007", "\u202F",
})


def _is_breakable_space(ch: str) -> bool:
    return ch.isspace() and ch not in MANDATORY_LINE_BREAKS and ch not in NON_BREAKING_SPACES


def _split_mandatory_paragraphs(text: str) -> list[str]:
    norm = text.replace("\r\n", "\n")
    paras: list[str] = []
    cur: list[str] = []
    for ch in norm:
        if ch in MANDATORY_LINE_BREAKS:
            paras.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    paras.append("".join(cur))
    return paras


def _tokenize_breakable_runs(para: str) -> list[tuple[str, str]]:
    """Split a single paragraph into [(preceding_sep, word), ...] on Unicode breakable spaces, keeping NBSP inside runs."""
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(para)
    while i < n:
        sep_start = i
        while i < n and _is_breakable_space(para[i]):
            i += 1
        sep = para[sep_start:i]
        word_start = i
        while i < n and not _is_breakable_space(para[i]):
            i += 1
        word = para[word_start:i]
        if word:
            tokens.append((sep if tokens else "", word))
    return tokens


def _fits_text_box_2d(
    text: str,
    width_px: float,
    height_px: float,
    font_path: Path,
    font_size_px: float,
    line_height_px: float,
    *,
    allow_wrap: bool,
) -> bool:
    """Verify both horizontal and vertical fit via greedy 2D wrapping preserving Unicode break rules and separator widths."""
    if not text:
        return True
    if not allow_wrap:
        if any(ch in MANDATORY_LINE_BREAKS for ch in text):
            return False
        return (
            _measure_ttf_width_px(text, font_path, font_size_px) <= width_px
            and line_height_px <= height_px
        )
    lines = 0
    for para in _split_mandatory_paragraphs(text):
        tokens = _tokenize_breakable_runs(para)
        if not tokens:
            lines += 1
            continue
        lines += 1
        cur_w = 0.0
        has_run = False
        for sep, word in tokens:
            w = _measure_ttf_width_px(word, font_path, font_size_px)
            if w > width_px:
                return False
            if not has_run:
                cur_w = w
                has_run = True
            else:
                sep_w = _measure_ttf_width_px(sep, font_path, font_size_px)
                if cur_w + sep_w + w <= width_px:
                    cur_w += sep_w + w
                else:
                    lines += 1
                    cur_w = w
    return (lines * line_height_px) <= height_px


def _parse_px_dimension(raw: object) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    if isinstance(raw, dict) and isinstance(raw.get("value"), (int, float)):
        return float(raw["value"])
    if isinstance(raw, str):
        m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*px\s*$", raw)
        if m:
            return float(m.group(1))
    return 0.0


def evaluate_scaling_layout(
    scale_percent: int,
    *,
    physical_width: int = 1920,
    tokens_path: Path = DEFAULT_TOKENS,
    ribbon_path: Path = ribbon_spec.DEFAULT_WORD_RIBBON,
    omitted_keytip_ids: frozenset[str] = frozenset(),
    control_label_overrides: dict[str, str] | None = None,
    focus_ring_width_override_px: float | None = None,
) -> dict[str, object]:
    """Compute effective logical width, verify every real displaced command via KeyTips, check label fit and 2 px ring."""
    if scale_percent not in (100, 150, 200):
        raise ValueError(f"Unsupported scale_percent: {scale_percent}")
    logical_width = int(round(physical_width * 100 / scale_percent))
    home_layout = ribbon_spec.solve_ribbon_layout(ribbon_spec.WORD_HOME_SCALE_SPECS, logical_width)
    groups_fit = (
        home_layout.total_visible_width + (24 if home_layout.has_overflow_chevron else 0)
        <= home_layout.available_width
    )

    # 1. Verify EVERY actual displaced control ID from design/inventory/word/ribbon.json is reachable via KeyTipModel.
    controls_by_group = _word_ribbon_controls_by_group(ribbon_path)
    collapsed_maps: dict[str, dict[str, str]] = {}
    overflow_map: dict[str, str] = {}
    tab_map: dict[str, str] = {}
    expected_displaced_ids: list[str] = []

    for gi, g in enumerate(home_layout.visible_groups):
        if g.state != "collapsed":
            continue
        ctrls = controls_by_group.get(g.group_id, [])
        if not ctrls:
            continue
        g_key = f"G{gi + 1}"
        tab_map[g_key] = g.group_id
        cmap: dict[str, str] = {}
        for ci, ctrl in enumerate(ctrls):
            cid = ctrl["id"]
            expected_displaced_ids.append(cid)
            if cid not in omitted_keytip_ids:
                cmap[f"C{ci + 1:02d}"] = cid
        collapsed_maps[g.group_id] = cmap

    ov_idx = 0
    for g in home_layout.overflow_groups:
        ctrls = controls_by_group.get(g.group_id, [])
        for ctrl in ctrls:
            ov_idx += 1
            cid = ctrl["id"]
            expected_displaced_ids.append(cid)
            if cid not in omitted_keytip_ids:
                overflow_map[f"O{ov_idx:02d}"] = cid
    if overflow_map:
        tab_map["OV"] = "ribbon.overflow"

    kt = ribbon_spec.KeyTipModel(
        root_map={"H": "word.home"},
        tab_maps={"word.home": tab_map},
        collapsed_group_maps=collapsed_maps,
        overflow_map=overflow_map,
    )
    for g_key, gid in tab_map.items():
        if gid == "ribbon.overflow":
            continue
        for c_key in collapsed_maps.get(gid, {}):
            kt.press_alt()
            kt.press_key("H")
            for ch in g_key:
                kt.press_key(ch)
            for ch in c_key:
                kt.press_key(ch)
    for o_key in overflow_map:
        kt.press_alt()
        kt.press_key("H")
        kt.press_key("O")
        kt.press_key("V")
        for ch in o_key:
            kt.press_key(ch)
    all_displaced_reached = (kt.invoked == expected_displaced_ids)

    # 2. Check REAL visible control labels AND group footers in 2D (width + wrapped line height) using bundled Selawik TTF.
    tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
    font_meta = tokens["$extensions"]["com.rizonesoft.office"]["fontMetricsAt9pt"]
    font_path = ROOT / font_meta["chosenFontFile"]
    caption_px = _parse_px_dimension(tokens["font"]["size"]["caption"]["$value"]) or 11.0
    body_px = _parse_px_dimension(tokens["font"]["size"]["body"]["$value"]) or 12.0
    line_height_px = float(font_meta["reference"]["selawik"]["lineHeightPx"]) * (caption_px / body_px)
    overrides = control_label_overrides or {}
    clipped_labels: list[str] = []
    checked_control_labels = 0
    for g in home_layout.visible_groups:
        # Check group footer label in 2D (collapsed groups may wrap up to 2 lines in 32 px; expanded fit 1 line in 18 px).
        grp_allow_wrap = (g.state == "collapsed")
        grp_h = 32.0 if grp_allow_wrap else 18.0
        if not _fits_text_box_2d(
            g.label, float(g.width), grp_h, font_path, caption_px, line_height_px, allow_wrap=grp_allow_wrap
        ):
            clipped_labels.append(g.label)
        # Check every real labeled control inside visible non-collapsed groups in 2D against its measured control bounds.
        if g.state != "collapsed":
            for ctrl in controls_by_group.get(g.group_id, []):
                bounds = ctrl.get("bounds") or {}
                cw = int(bounds.get("width", 0))
                ch = int(bounds.get("height", 0))
                if cw < 40 or ctrl.get("controlType") in ("gallery", "comboBox", "editBox", "spinner"):
                    continue
                lbl = overrides.get(ctrl["id"], ctrl.get("label") or "")
                checked_control_labels += 1
                is_tall = ch >= 50
                avail_h = max(0.0, float(ch) - 40.0) if is_tall else float(ch)
                if not _fits_text_box_2d(
                    lbl, float(cw), avail_h, font_path, caption_px, line_height_px, allow_wrap=is_tall
                ):
                    clipped_labels.append(f"{ctrl['id']}:{lbl}")
    labels_fit = not clipped_labels

    # 3. Verify visible exact 2 px focus ring width (from spacing.0-5 token) AND non-empty light/forced-colours tokens.
    focus_border_token = tokens["color"]["theme"]["white"]["border"]["focus"]["$value"]
    hc_focus_role = tokens["$extensions"]["com.rizonesoft.office"]["highContrastRoles"]["border"]["focus"]
    token_ring_px = _parse_px_dimension(tokens["spacing"]["0-5"]["$value"])
    ring_width_px = token_ring_px if focus_ring_width_override_px is None else float(focus_ring_width_override_px)
    focus_ring_valid = bool(focus_border_token) and bool(hc_focus_role) and ring_width_px == 2.0

    return {
        "scalePercent": scale_percent,
        "logicalWidth": logical_width,
        "availableWidth": home_layout.available_width,
        "focusBorderToken": focus_border_token,
        "highContrastFocusRole": hc_focus_role,
        "focusRingWidthPx": ring_width_px,
        "focusRingValid": focus_ring_valid,
        "labelsFit": labels_fit,
        "checkedControlLabels": checked_control_labels,
        "clippedLabels": clipped_labels,
        "noClipping": groups_fit and labels_fit,
        "allKeyboardRoutesReachable": all_displaced_reached,
        "expectedDisplacedIds": expected_displaced_ids,
        "invokedDisplacedIds": list(kt.invoked),
        "invokedDisplacedCount": len(kt.invoked),
        "groupStates": home_layout.states_by_label(),
        "overflowCount": len(home_layout.overflow_groups),
    }


def evaluate_forced_colours_round_trip(
    saved_preference: str,
    *,
    os_scheme: str = "light",
    tokens_path: Path = DEFAULT_TOKENS,
) -> dict[str, object]:
    """Verify entering Windows forced colours applies highContrastRoles and leaving restores saved_preference."""
    tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
    hc_roles = tokens["$extensions"]["com.rizonesoft.office"]["highContrastRoles"]
    before = design_tokens.resolve_theme_preference(saved_preference, os_scheme=os_scheme, forced_colors=False)
    during = design_tokens.resolve_theme_preference(saved_preference, os_scheme=os_scheme, forced_colors=True)
    after = design_tokens.resolve_theme_preference(during["savedPreference"], os_scheme=os_scheme, forced_colors=False)
    return {
        "before": before,
        "during": during,
        "after": after,
        "focusRole": hc_roles["border"]["focus"],
        "selectionBg": hc_roles["surface"]["selection"],
        "selectionFg": hc_roles["text"]["onSelection"],
        "disabledFg": hc_roles["text"]["disabled"],
    }


# ---------------------------------------------------------------------------
# 5. Chapter validator
# ---------------------------------------------------------------------------

def _extract_accessibility_chapter(spec_text: str) -> str:
    m = re.search(r"(?m)^## Accessibility[ \t]*$", spec_text)
    if not m:
        return ""
    rest = spec_text[m.end():]
    nxt = re.search(r"(?m)^## [^\n]+$", rest)
    return rest[:nxt.start()] if nxt else rest


def validate_accessibility_spec(
    *,
    spec_path: Path = DEFAULT_SPEC,
    schema_path: Path = DEFAULT_SCHEMA,
    tokens_path: Path = DEFAULT_TOKENS,
    shortcuts_path: Path = DEFAULT_WORD_SHORTCUTS,
) -> list[str]:
    """Validate design/SPEC.md ## Accessibility against WCAG 2.2 AA, schema.json, tokens.json, and word/shortcuts.json."""
    problems: list[str] = []
    spec_text = spec_path.read_text(encoding="utf-8")
    chapter = _extract_accessibility_chapter(spec_text)
    if not chapter:
        return [f"{spec_path}: missing '## Accessibility' chapter"]

    # 1. Verify WCAG 2.2 AA matrix has every required criterion with behaviour, test procedure, and pass condition.
    wcag_rows: dict[str, tuple[str, str, str]] = {}
    for line in chapter.splitlines():
        if not line.strip().startswith("|"):
            continue
        parts = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(parts) == 4 and re.fullmatch(r"`?\d+\.\d+\.\d+`?", parts[0]):
            cid = parts[0].strip("`")
            wcag_rows[cid] = (parts[1], parts[2], parts[3])
    for cid in WCAG_22_AA_CRITERIA:
        row = wcag_rows.get(cid)
        if row is None:
            problems.append(f"{spec_path}: ## Accessibility WCAG 2.2 AA matrix missing criterion `{cid}`")
        elif any(not cell for cell in row):
            problems.append(f"{spec_path}: ## Accessibility WCAG criterion `{cid}` has empty behaviour/test/pass cell")

    # 2. Verify all 22 schema.json controlType values have complete 5-column UIA/ARIA rows inside ## Accessibility.
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema_types: list[str] = schema["$defs"]["record"]["properties"]["controlType"]["enum"]
    role_rows: dict[str, tuple[str, str, str, str]] = {}
    for line in chapter.splitlines():
        if not line.strip().startswith("|"):
            continue
        parts = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(parts) == 5 and parts[0].startswith("`") and parts[0].endswith("`"):
            ct_name = parts[0].strip("`")
            if ct_name in schema_types:
                role_rows[ct_name] = (parts[1], parts[2], parts[3], parts[4])
    for ctype in schema_types:
        row = role_rows.get(ctype)
        if row is None:
            problems.append(f"{spec_path}: ## Accessibility missing UIA/ARIA role mapping row for `{ctype}`")
        elif any(not cell for cell in row):
            problems.append(f"{spec_path}: ## Accessibility UIA/ARIA row for `{ctype}` has empty mapping cell(s)")
        else:
            expected_uia = str(CONTROL_ACCESSIBILITY_MAP[ctype]["uia"])
            expected_aria = str(CONTROL_ACCESSIBILITY_MAP[ctype]["aria"])
            expected_aria_tokens = tuple(CONTROL_ACCESSIBILITY_MAP[ctype]["ariaTokens"])
            uia_tok = row[0].strip("`")
            if row[2].count("`") % 2 != 0:
                problems.append(
                    f"{spec_path}: ## Accessibility ARIA column for `{ctype}` has unbalanced backticks"
                )
            aria_tokens = tuple(re.findall(r"`([^`]+)`", row[2]))
            aria_tok = aria_tokens[0] if aria_tokens else ""
            if uia_tok != expected_uia:
                problems.append(
                    f"{spec_path}: ## Accessibility UIA ControlType for `{ctype}` is {uia_tok!r}, expected {expected_uia!r}"
                )
            if aria_tok != expected_aria:
                problems.append(
                    f"{spec_path}: ## Accessibility ARIA role for `{ctype}` is {aria_tok!r}, expected {expected_aria!r}"
                )
            if aria_tokens != expected_aria_tokens:
                problems.append(
                    f"{spec_path}: ## Accessibility ARIA tokens for `{ctype}` are {aria_tokens!r}, expected {expected_aria_tokens!r}"
                )

    # 3. Verify required F6, KeyTips, shortcut inventory, remapping, high contrast, and scaling citations.
    for required_token in (
        "F6",
        "Shift+F6",
        "High contrast",
        "word.shortcut.next-pane",
        "word.shortcut.prev-pane",
        "word.shortcut.hyperlink",
        "design/inventory/word/shortcuts.json",
        "shell.keytips.layer",
        "highContrastRoles",
        "100%",
        "150%",
        "200%",
        "D03 T01 §13",
    ):
        if required_token not in chapter:
            problems.append(f"{spec_path}: ## Accessibility missing required reference `{required_token}`")

    # 4. Verify shortcut inventory loads cleanly and scaling at 100/150/200% has zero clipping.
    shortcuts = json.loads(shortcuts_path.read_text(encoding="utf-8"))
    if len(shortcuts) < 350:
        problems.append(f"{shortcuts_path}: unexpected shortcut count {len(shortcuts)}")
    for scale in (100, 150, 200):
        res = evaluate_scaling_layout(scale)
        if not res["noClipping"] or not res["allKeyboardRoutesReachable"]:
            problems.append(f"Scaling layout failed at {scale}%: {res}")

    # 5. Verify forced-colours roles exist in tokens.json and survive round-trip.
    rt = evaluate_forced_colours_round_trip("colorful", tokens_path=tokens_path)
    if rt["during"]["activeTheme"] != "high-contrast" or rt["after"]["activeTheme"] != "colorful":
        problems.append(f"Forced-colours round-trip failed: {rt}")

    return problems
