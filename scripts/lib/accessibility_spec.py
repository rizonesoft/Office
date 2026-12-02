# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Accessibility Chapter validator and behavioral reference models (D02 T02 §13)."""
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

# Complete 22-type UIA ControlType, UIA Pattern, ARIA role, name source, and state contract.
CONTROL_ACCESSIBILITY_MAP: dict[str, dict[str, object]] = {
    "button": {"uia": "Button", "patterns": ("Invoke",), "aria": "button", "name": "visible label or aria-label", "decorative": False},
    "splitButton": {"uia": "SplitButton", "patterns": ("Invoke", "ExpandCollapse"), "aria": "button + menu button", "name": "primary label; chevron '<label> options'", "decorative": False},
    "dropdown": {"uia": "ComboBox", "patterns": ("ExpandCollapse", "Selection"), "aria": "combobox", "name": "visible label or associated label", "decorative": False},
    "gallery": {"uia": "List", "patterns": ("Selection", "ExpandCollapse", "Scroll"), "aria": "listbox", "name": "group/gallery label", "decorative": False},
    "galleryItem": {"uia": "ListItem", "patterns": ("SelectionItem", "Invoke"), "aria": "option", "name": "item label", "decorative": False},
    "comboBox": {"uia": "ComboBox", "patterns": ("Value", "ExpandCollapse"), "aria": "combobox", "name": "associated label", "decorative": False},
    "checkBox": {"uia": "CheckBox", "patterns": ("Toggle",), "aria": "checkbox", "name": "visible label", "decorative": False},
    "radioButton": {"uia": "RadioButton", "patterns": ("SelectionItem",), "aria": "radio", "name": "visible label", "decorative": False},
    "toggleButton": {"uia": "Button", "patterns": ("Toggle",), "aria": "button (aria-pressed)", "name": "visible label or tooltip", "decorative": False},
    "spinner": {"uia": "Spinner", "patterns": ("RangeValue", "Value"), "aria": "spinbutton", "name": "associated label", "decorative": False},
    "dialogLauncher": {"uia": "Button", "patterns": ("Invoke",), "aria": "button", "name": "explicit aria-label ('<Group> Settings')", "decorative": False},
    "menu": {"uia": "MenuItem", "patterns": ("ExpandCollapse",), "aria": "menuitem", "name": "visible label", "decorative": False},
    "dynamicMenu": {"uia": "MenuItem", "patterns": ("ExpandCollapse",), "aria": "menuitem", "name": "visible label", "decorative": False},
    "colorPicker": {"uia": "SplitButton", "patterns": ("Invoke", "ExpandCollapse"), "aria": "button + grid popup", "name": "label + active colour name", "decorative": False},
    "editBox": {"uia": "Edit", "patterns": ("Value", "Text"), "aria": "textbox", "name": "associated label", "decorative": False},
    "label": {"uia": "Text", "patterns": (), "aria": "none / label", "name": "text content", "decorative": False},
    "separator": {"uia": "Separator", "patterns": (), "aria": "separator (aria-hidden if visual)", "name": "none (decorative)", "decorative": True},
    "box": {"uia": "Group", "patterns": (), "aria": "group", "name": "container label or none", "decorative": True},
    "buttonGroup": {"uia": "Group", "patterns": (), "aria": "group", "name": "cluster label", "decorative": False},
    "listBox": {"uia": "List", "patterns": ("Selection", "Scroll"), "aria": "listbox", "name": "associated label", "decorative": False},
    "slider": {"uia": "Slider", "patterns": ("RangeValue",), "aria": "slider", "name": "visible label + percentage", "decorative": False},
    "tab": {"uia": "TabItem", "patterns": ("SelectionItem",), "aria": "tab", "name": "tab label", "decorative": False},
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
    if not enabled and disabled_reason:
        node["ariaDescribedBy"] = f"{control_id}.disabled-reason"
        node["disabledReason"] = disabled_reason
    if control_type == "splitButton":
        node["children"] = [
            {"ariaRole": "button", "name": label.strip(), "uiaControlType": "Button"},
            {"ariaRole": "button", "name": f"{label.strip()} options", "ariaHasPopup": "menu",
             "ariaExpanded": bool(expanded), "uiaControlType": "Button"},
        ]
    if pressed is not None:
        node["ariaPressed"] = bool(pressed)
    if checked is not None:
        node["ariaChecked"] = bool(checked)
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
    _overlay_stack: list[tuple[str, str, str]] = field(default_factory=list)  # (overlay_id, prior_region, prior_el)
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

    def open_overlay(self, overlay_id: str) -> None:
        self._overlay_stack.append((overlay_id, self.active_region, self.active_element))
        self.active_region = overlay_id
        self.active_element = f"{overlay_id}.first"

    def close_overlay(self) -> tuple[str, str]:
        if not self._overlay_stack:
            return self.active_region, self.active_element
        _oid, prior_region, prior_el = self._overlay_stack.pop()
        self.active_region = prior_region if prior_region in self.active_cycle() else "shell.region.documentArea"
        self.active_element = prior_el if self.active_region == prior_region else "document.caret"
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
        # {scope: {chord: target_command_id_or_None_if_removed}}
        self.overrides: dict[str, dict[str, str | None]] = {
            sc: dict(chords) for sc, chords in (overrides or {}).items()
        }

    def assign(self, scope: str, chord: str, target: str) -> tuple[bool, str]:
        if chord in RESERVED_CHORDS:
            return False, f"Shortcut {chord!r} is reserved for shell navigation and cannot be reassigned"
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
    """Resolves keystrokes against design/inventory/word/shortcuts.json + ShortcutRemapStore + shell scope."""

    def __init__(self, records: list[dict], remaps: ShortcutRemapStore | None = None) -> None:
        self.remaps = remaps or ShortcutRemapStore()
        self.by_scope: dict[str, dict[str, dict]] = {}
        for rec in records:
            sc = rec.get("scope") or "document"
            ch = rec.get("shortcut")
            if ch:
                self.by_scope.setdefault(sc, {})[ch] = rec

    @classmethod
    def from_inventory(cls, path: Path = DEFAULT_WORD_SHORTCUTS, remaps: ShortcutRemapStore | None = None) -> "ShortcutRouter":
        return cls(json.loads(path.read_text(encoding="utf-8")), remaps=remaps)

    def resolve(self, chord: str, *, active_scopes: tuple[str, ...] = ("document",)) -> dict[str, object]:
        # Shell Alt+Q always opens shell search regardless of document focus; Ctrl+K in document stays hyperlink.
        if chord == "Alt+Q":
            return {"owner": "shell.titlebar.search", "action": "focus-search", "scope": "shell", "source": "shell"}
        if chord == "Escape":
            return {"owner": active_scopes[0] if active_scopes else "document", "action": "cancel-chord",
                    "scope": active_scopes[0] if active_scopes else "document", "source": "builtin"}
        ordered = [s for s in SCOPE_PRECEDENCE if s in active_scopes]
        for sc in ordered:
            sc_overrides = self.remaps.overrides.get(sc, {})
            if chord in sc_overrides:
                override_target = sc_overrides[chord]
                if override_target is None:
                    return {"owner": None, "action": "unbound", "scope": sc, "source": "user-removed"}
                return {"owner": override_target, "action": "invoke", "scope": sc, "source": "user-remap"}
            rec = self.by_scope.get(sc, {}).get(chord)
            if rec is not None:
                target = rec.get("target") or rec["id"]
                return {"owner": target, "action": "invoke", "scope": sc, "source": "inventory", "recordId": rec["id"]}
        if chord == "Ctrl+K" and "document" in active_scopes:
            return {"owner": shell_layout.resolve_shortcut("Ctrl+K", focus_scope="document")["owner"],
                    "action": "invoke", "scope": "document", "source": "shell-invariant"}
        return {"owner": None, "action": "unmatched", "scope": ordered[0] if ordered else "document", "source": "none"}


# ---------------------------------------------------------------------------
# 4. DPI / text scaling (100%, 150%, 200%) and forced-colours round-trip
# ---------------------------------------------------------------------------

def evaluate_scaling_layout(scale_percent: int, *, physical_width: int = 1920) -> dict[str, object]:
    """Compute effective logical width and ribbon reflow via §4 solve_ribbon_layout at 100%, 150%, or 200%."""
    if scale_percent not in (100, 150, 200):
        raise ValueError(f"Unsupported scale_percent: {scale_percent}")
    logical_width = int(round(physical_width * 100 / scale_percent))
    home_layout = ribbon_spec.solve_ribbon_layout(ribbon_spec.WORD_HOME_SCALE_SPECS, logical_width)
    no_clip = (
        home_layout.total_visible_width + (24 if home_layout.has_overflow_chevron else 0)
        <= home_layout.available_width
    )
    all_routes_present = all(bool(g.keyboard_route) for g in home_layout.visible_groups + home_layout.overflow_groups)
    return {
        "scalePercent": scale_percent,
        "logicalWidth": logical_width,
        "availableWidth": home_layout.available_width,
        "focusRingPx": 2,
        "noClipping": no_clip,
        "allKeyboardRoutesReachable": all_routes_present,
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

    # 2. Verify all 22 schema.json controlType values have UIA + ARIA + name-source rows inside ## Accessibility.
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema_types: list[str] = schema["$defs"]["record"]["properties"]["controlType"]["enum"]
    for ctype in schema_types:
        if f"| `{ctype}` |" not in chapter:
            problems.append(f"{spec_path}: ## Accessibility missing UIA/ARIA role mapping row for `{ctype}`")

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
