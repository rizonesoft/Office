# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Backstage frame, navigation, document lifecycle, Print/Export, Account/Options and SPEC validator (D02 T02 §5)."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable

try:
    from backstage_options_manifest import (
        SHELL_BACKSTAGE_RECORDS,
        WORD_BACKSTAGE_RECORDS,
        WORD_BACKSTAGE_STATE_RECORDS,
        WORD_OPTIONS_RECORDS,
        WORD_OPTIONS_SETTING_OWNERS,
    )
    from design_tokens import resolve_theme_preference
    from shell_layout import AutoSaveModel, SearchFlyoutModel, SearchResultItem
except ImportError:
    from scripts.lib.backstage_options_manifest import (
        SHELL_BACKSTAGE_RECORDS,
        WORD_BACKSTAGE_RECORDS,
        WORD_BACKSTAGE_STATE_RECORDS,
        WORD_OPTIONS_RECORDS,
        WORD_OPTIONS_SETTING_OWNERS,
    )
    from scripts.lib.design_tokens import resolve_theme_preference
    from scripts.lib.shell_layout import AutoSaveModel, SearchFlyoutModel, SearchResultItem

ROOT = Path(__file__).resolve().parents[2]
CHROME_PATH = ROOT / "design" / "inventory" / "shell" / "chrome.json"
BACKSTAGE_PATH = ROOT / "design" / "inventory" / "word" / "backstage.json"
BACKSTAGE_STATES_PATH = ROOT / "design" / "inventory" / "word" / "backstage-states.json"
OPTIONS_PATH = ROOT / "design" / "inventory" / "word" / "options.json"
SHORTCUTS_PATH = ROOT / "design" / "inventory" / "word" / "shortcuts.json"
TOKENS_PATH = ROOT / "design" / "tokens" / "tokens.json"
SPEC_PATH = ROOT / "design" / "SPEC.md"

NAV_ORDER = (
    ("word.backstage.home", "H"),
    ("word.backstage.new", "N"),
    ("word.backstage.open", "O"),
    ("word.backstage.info", "I"),
    ("word.backstage.save", "S"),
    ("word.backstage.save-as", "A"),
    ("word.backstage.print", "P"),
    ("word.backstage.share", "Z"),
    ("word.backstage.export", "E"),
    ("word.backstage.close", "C"),
    ("word.backstage.account", "D"),
    ("word.backstage.options", "T"),
)

# Measured fhd-100 (1920x1032) top-group y-offsets from design/inventory/word/backstage.json.
NAV_TOP_Y = {
    "word.backstage.home": 93,
    "word.backstage.new": 133,
    "word.backstage.open": 173,
    "word.backstage.info": 229,
    "word.backstage.save": 269,
    "word.backstage.save-as": 309,
    "word.backstage.print": 405,
    "word.backstage.share": 445,
    "word.backstage.export": 541,
    "word.backstage.close": 581,
}

# All 17 captured Save As formats from design/inventory/word/backstage.json (save-as-type children).
SAVE_AS_FORMATS: dict[str, dict[str, Any]] = {
    "word-document-docx": {"ext": ".docx", "lossy": False},
    "word-macro-enabled-document-docm": {"ext": ".docm", "lossy": False},
    "word-97-2003-document-doc": {"ext": ".doc", "lossy": True},
    "word-template-dotx": {"ext": ".dotx", "lossy": False},
    "word-macro-enabled-template-dotm": {"ext": ".dotm", "lossy": False},
    "word-97-2003-template-dot": {"ext": ".dot", "lossy": True},
    "pdf-pdf": {"ext": ".pdf", "lossy": True},
    "xps-document-xps": {"ext": ".xps", "lossy": True},
    "single-file-web-page-mht-mhtml": {"ext": ".mht", "lossy": True},
    "web-page-htm-html": {"ext": ".htm", "lossy": True},
    "web-page-filtered-htm-html": {"ext": ".htm", "lossy": True},
    "rich-text-format-rtf": {"ext": ".rtf", "lossy": True},
    "plain-text-txt": {"ext": ".txt", "lossy": True},
    "word-xml-document-xml": {"ext": ".xml", "lossy": False},
    "word-2003-xml-document-xml": {"ext": ".xml", "lossy": True},
    "strict-open-xml-document-docx": {"ext": ".docx", "lossy": False},
    "opendocument-text-odt": {"ext": ".odt", "lossy": True},
}

DEFAULT_FORMAT_BY_EXT: dict[str, str] = {
    ".docx": "word-document-docx",
    ".docm": "word-macro-enabled-document-docm",
    ".doc": "word-97-2003-document-doc",
    ".dotx": "word-template-dotx",
    ".dotm": "word-macro-enabled-template-dotm",
    ".dot": "word-97-2003-template-dot",
    ".pdf": "pdf-pdf",
    ".xps": "xps-document-xps",
    ".mht": "single-file-web-page-mht-mhtml",
    ".htm": "web-page-htm-html",
    ".rtf": "rich-text-format-rtf",
    ".txt": "plain-text-txt",
    ".xml": "word-xml-document-xml",
    ".odt": "opendocument-text-odt",
}

REQUIRED_SUBSECTIONS = (
    "### Frame and navigation",
    "### Home, New and Open",
    "### Info, Save, Save As, Share and Close",
    "### Print",
    "### Export",
    "### Account",
    "### Options",
)

DOCUMENT_STATES = (
    "saved",
    "read-only",
    "read-only-recommended",
    "final",
    "compatibility",
    "personal-information-removed",
    "protected-view",
    "signed",
)

STATE_OVERRIDES = (
    "location-information-2",
    "alert-read-only-document",
    "alert-compatibility-mode",
    "alert-protected-view",
    "Edit Anyway",
)

REQUIRED_SHORTCUT_IDS = (
    "word.shortcut.open-using-backstage",
    "word.shortcut.open",
    "word.shortcut.new-default",
    "word.shortcut.save",
    "word.shortcut.save-as",
    "word.shortcut.print",
    "word.shortcut.doc-close",
    "word.shortcut.hyperlink",
)

REQUIRED_ACTION_TOKENS = (
    "word.backstage.home.draft-with-copilot-create-prompt",
    "word.backstage.home.new.new",
    "word.backstage.home.open",
    "word.backstage.new.new",
    "word.backstage.open.open",
    "word.backstage.open.recent-documents",
    "word.backstage.open.recover-unsaved-documents",
    "word.backstage.info.properties",
    "word.backstage.info.protect-document.protect-document",
    "word.backstage.info.inspect-document.check-for-issues",
    "word.backstage.info.version-history.version-history",
    "word.backstage.info.manage-document.manage-document",
    "delete-all-unsaved-documents",
    "word.backstage.save-as",
    "word.backstage.print.print.print",
    "word.backstage.print.print-preview",
    "printer-properties",
    "page-setup",
    "printer.which-printer",
    "two-sided-printing",
    "collation",
    "orientation",
    "page-size",
    "margins",
    "pages-per-sheet",
    "previous-page",
    "current-page",
    "next-page",
    "zoom-to-page",
    "word.backstage.share",
    "shell.tabrow.share",
    "shell.tabrow.share.copy-link",
    "shell.tabrow.share.manage-access",
    "word.backstage.export.publishing-features",
    "create-pdf-xps-document",
    "change-file-type",
    "word.backstage.account.office-theme.office-theme",
    "shell.titlebar.account",
    "word.options",
    "word.options.ok",
    "word.options.cancel",
    "word.options.general.personalize-your-copy-of-microsoft-office.office-theme",
    "size.backstageNavWidth",
    "size.titlebarHeight",
    "D03 T01 §13",
)

VALID_THEME_PREFS = frozenset({"use-system-setting", "colorful", "dark-gray", "black", "white"})
EDITABLE_PROPERTIES = frozenset({"title", "tags", "comments", "author"})
READONLY_PROPERTIES = frozenset({"size", "pages", "words", "total-editing-time", "last-modified-by"})
LOSSY_FORMATS = frozenset({".txt", ".rtf", ".doc", ".odt", ".htm", ".html", ".mht", ".mhtml"})
INVALID_FILENAME_CHARS = set('<>:"/\\|?*')

SHARED_OPTIONS_CATEGORIES = (
    "general",
    "save",
    "language",
    "accessibility",
    "advanced",
    "customize-ribbon",
    "quick-access-toolbar",
    "add-ins",
    "trust-center",
)


@dataclass(frozen=True)
class BackstageRect:
    x: int
    y: int
    width: int
    height: int


def _resolve_px(tokens_data: dict | None, token_name: str, default_px: int) -> int:
    if not isinstance(tokens_data, dict):
        return default_px
    size_node = tokens_data.get("size", {}).get(token_name)
    if not isinstance(size_node, dict):
        return default_px
    val = size_node.get("$value")
    if isinstance(val, dict) and isinstance(val.get("value"), (int, float)):
        return int(val["value"])
    if isinstance(val, str) and val.startswith("{spacing.") and val.endswith("}"):
        sp_key = val[len("{spacing.") : -1]
        sp_node = tokens_data.get("spacing", {}).get(sp_key)
        if isinstance(sp_node, dict) and isinstance(sp_node.get("$value"), dict):
            return int(sp_node["$value"]["value"])
    return default_px


def compute_backstage_frame(
    window_w: int,
    window_h: int,
    *,
    tokens_data: dict | None = None,
) -> dict[str, Any]:
    """Compute Backstage frame regions matching fhd-100 measured bounds and narrow collapse with scroll reachability."""
    title_h = _resolve_px(tokens_data, "titlebarHeight", 48)
    full_nav_w = _resolve_px(tokens_data, "backstageNavWidth", 160)
    collapsed = window_w < 800
    nav_w = 48 if collapsed else min(full_nav_w, max(48, window_w // 4))
    body_h = max(0, window_h - title_h)
    content_w = max(0, window_w - nav_w)

    nav_items: dict[str, BackstageRect] = {}
    for nav_id, _ in NAV_ORDER:
        if nav_id in NAV_TOP_Y:
            nav_items[nav_id] = BackstageRect(0, NAV_TOP_Y[nav_id], nav_w, 40)
        elif nav_id == "word.backstage.account":
            nav_items[nav_id] = BackstageRect(0, max(621, window_h - 96), nav_w, 40)
        elif nav_id == "word.backstage.options":
            nav_items[nav_id] = BackstageRect(0, max(661, window_h - 56), nav_w, 40)
    content_bottom = max(r.y + r.height for r in nav_items.values())
    scrollable = content_bottom > window_h

    return {
        "frame": BackstageRect(0, 0, window_w, window_h),
        "titlebar": BackstageRect(42, 0, min(939, max(0, window_w - 42)), title_h),
        "navBar": BackstageRect(0, title_h, nav_w, body_h),
        "navList": BackstageRect(0, title_h, nav_w, body_h),
        "back": BackstageRect(0, title_h, nav_w, 45),
        "contentPane": BackstageRect(nav_w, title_h, content_w, body_h),
        "navCollapsed": collapsed,
        "navScrollable": scrollable,
        "navItems": nav_items,
    }


def scroll_nav_to_item(frame: dict[str, Any], item_id: str) -> dict[str, Any]:
    """Scroll the Backstage nav rail so `item_id` has a visible pointer hit rectangle inside `navBar`."""
    if item_id not in frame["navItems"]:
        raise KeyError(f"Unknown nav item {item_id!r}")
    nav_bar: BackstageRect = frame["navBar"]
    item: BackstageRect = frame["navItems"][item_id]
    viewport_top = nav_bar.y
    viewport_bottom = nav_bar.y + nav_bar.height
    scroll_y = 0
    if item.y + item.height > viewport_bottom:
        scroll_y = (item.y + item.height) - viewport_bottom
    visible_y = item.y - scroll_y
    hit_rect = BackstageRect(item.x, visible_y, item.width, item.height)
    reachable = viewport_top <= hit_rect.y and (hit_rect.y + hit_rect.height) <= viewport_bottom
    return {"scrollY": scroll_y, "hitRect": hit_rect, "reachable": reachable}


class BackstageNavigator:
    """Keyboard routing, KeyTips, nested Esc focus restoration, and captured shortcut dispatch."""

    KEYTIP_TO_PAGE = {kt: nav_id for nav_id, kt in NAV_ORDER}

    def __init__(self) -> None:
        self.is_open = False
        self.active_page: str | None = None
        self.focus: str = "document"
        self.originating_focus: str = "document"
        self.modal_stack: list[tuple[str, str]] = []  # (modal_id, trigger_focus)
        self.dispatched_commands: list[str] = []

    def open_backstage(self, *, trigger: str = "shell.tabrow.file", page: str = "word.backstage.home") -> None:
        if not self.is_open:
            self.originating_focus = self.focus
        self.is_open = True
        self.active_page = page
        self.focus = page
        self.dispatched_commands.append(f"open:{trigger}:{page}")

    def press_keytip(self, keytip: str, *, disabled_nav: set[str] | None = None) -> tuple[bool, str]:
        kt = keytip.strip().upper()
        target = self.KEYTIP_TO_PAGE.get(kt)
        if not target:
            return False, f"Unknown Backstage KeyTip {keytip!r}"
        if disabled_nav and target in disabled_nav:
            return False, f"{target} is disabled in the current document state."
        if not self.is_open:
            self.open_backstage(trigger="Alt+F", page=target)
            return True, target
        if target == "word.backstage.options":
            self.open_modal("word.options", trigger_focus="word.backstage.options")
            return True, "word.options"
        if target in ("word.backstage.close", "word.backstage.save"):
            self.dispatched_commands.append(target)
            return True, target
        self.active_page = target
        self.focus = target
        self.dispatched_commands.append(target)
        return True, target

    def open_modal(self, modal_id: str, *, trigger_focus: str | None = None) -> None:
        self.modal_stack.append((modal_id, trigger_focus or self.focus))
        self.focus = modal_id

    def press_escape(self) -> str:
        if self.modal_stack:
            _, restore = self.modal_stack.pop()
            self.focus = restore
            return f"closed-modal:focus={self.focus}"
        if self.is_open:
            self.is_open = False
            self.active_page = None
            self.focus = self.originating_focus
            return f"closed-backstage:focus={self.focus}"
        return f"noop:focus={self.focus}"

    def activate_back(self) -> str:
        self.modal_stack.clear()
        self.is_open = False
        self.active_page = None
        self.focus = self.originating_focus
        return self.focus

    def handle_shortcut(self, shortcut: str) -> str:
        s = shortcut.strip()
        if s == "Alt+F":
            self.open_backstage(trigger="Alt+F", page="word.backstage.home")
            return "word.backstage.home"
        if s == "Ctrl+O":
            self.open_backstage(trigger="word.shortcut.open-using-backstage", page="word.backstage.open")
            return "word.backstage.open"
        if s == "Ctrl+F12":
            self.open_modal("os.file-picker", trigger_focus=self.focus)
            self.dispatched_commands.append("word.shortcut.open")
            return "os.file-picker"
        if s == "Ctrl+N":
            self.dispatched_commands.append("word.shortcut.new-default")
            return "new-blank-document"
        if s == "Ctrl+S":
            self.dispatched_commands.append("word.shortcut.save")
            return "word.backstage.save"
        if s == "F12":
            self.open_modal("word.dialogs.save-as", trigger_focus=self.focus)
            self.dispatched_commands.append("word.shortcut.save-as")
            return "word.dialogs.save-as"
        if s == "Ctrl+P":
            self.open_backstage(trigger="word.shortcut.print", page="word.backstage.print")
            return "word.backstage.print"
        if s == "Ctrl+W":
            self.dispatched_commands.append("word.shortcut.doc-close")
            return "word.backstage.close"
        if s == "Ctrl+K":
            self.dispatched_commands.append("word.command.hyperlink")
            return "word.command.hyperlink"
        return "unhandled"

    def search_backstage_action(
        self,
        command_id: str,
        label: str,
        availability_check: Callable[[], tuple[bool, str]],
    ) -> SearchFlyoutModel:
        enabled, reason = availability_check()
        flyout = SearchFlyoutModel(prior_focus=self.focus)
        flyout.open([
            SearchResultItem(
                command_id=command_id,
                label=label,
                enabled=enabled,
                disabled_reason=reason,
                availability_check=availability_check,
            )
        ])
        return flyout


@dataclass
class RecentEntry:
    path: str
    title: str
    modified_ts: int
    pinned: bool = False
    favorite: bool = False
    shared: bool = False
    exists_on_disk: bool = True


class HomeNewOpenModel:
    """Home, New and Open pages: recent/pinned persistence, search, templates, remote retry and picker cancel."""

    def __init__(self, entries: list[RecentEntry] | None = None, *, online_available: bool = True) -> None:
        self.entries: list[RecentEntry] = list(entries or [])
        self.online_available = online_available
        self.sort_by: str = "date-modified"
        self.sort_ascending: bool = False
        self.local_templates: list[str] = ["Blank Document", "Report", "Invoice"]
        self.online_templates: list[str] = ["Annual Report", "Modern Resume"]
        self.remote_places: dict[str, list[RecentEntry]] = {}
        self.remote_error: str = ""
        self.last_failed_remote: str | None = None
        self.active_document: dict[str, Any] | None = None
        self.last_notice: str = ""

    def list_entries(self, *, tab: str = "recent", query: str = "") -> dict[str, Any]:
        q = query.strip().casefold()
        items = list(self.entries)
        if tab == "favorites":
            items = [e for e in items if e.favorite or e.pinned]
        elif tab == "shared-with-me":
            if not self.online_available:
                self.remote_error = "Unable to reach Shared with Me while offline; Retry when connected."
                self.last_failed_remote = "shared-with-me"
                return {"items": [], "state": "remote-failed", "notice": self.remote_error, "canRetry": True}
            items = [e for e in items if e.shared]

        if not items:
            return {"items": [], "state": "empty", "notice": "No recent documents yet."}

        if q:
            items = [e for e in items if q in e.title.casefold() or q in e.path.casefold()]
            if not items:
                return {"items": [], "state": "no-match", "notice": f"No documents match {query!r}."}

        if self.sort_by == "name":
            items.sort(key=lambda e: (not e.pinned, e.title.casefold()), reverse=False)
            if not self.sort_ascending:
                pinned = sorted([e for e in items if e.pinned], key=lambda e: e.title.casefold(), reverse=True)
                unpinned = sorted([e for e in items if not e.pinned], key=lambda e: e.title.casefold(), reverse=True)
                items = pinned + unpinned
        else:
            pinned = sorted([e for e in items if e.pinned], key=lambda e: e.modified_ts, reverse=True)
            unpinned = sorted([e for e in items if not e.pinned], key=lambda e: e.modified_ts, reverse=True)
            items = pinned + unpinned

        return {"items": items, "state": "ready", "notice": ""}

    def toggle_pin(self, path: str) -> bool:
        for e in self.entries:
            if e.path == path:
                e.pinned = not e.pinned
                return e.pinned
        raise KeyError(f"Unknown recent entry: {path}")

    def remove_from_list(self, path: str) -> bool:
        """Removes the entry from the MRU list without deleting the underlying file on disk."""
        before = len(self.entries)
        self.entries = [e for e in self.entries if e.path != path]
        return len(self.entries) < before

    def open_file_location(self, path: str) -> tuple[bool, str]:
        for e in self.entries:
            if e.path == path:
                if not e.exists_on_disk:
                    self.last_notice = f"Cannot open location: {path} was moved or deleted."
                    return False, self.last_notice
                parent = str(Path(path).parent)
                return True, parent
        self.last_notice = f"Entry {path} not found."
        return False, self.last_notice

    def activate_entry(self, path: str) -> tuple[bool, str]:
        for e in self.entries:
            if e.path == path:
                if not e.exists_on_disk:
                    self.last_notice = f"File not found: {path}. Remove from list or Browse."
                    return False, self.last_notice
                self.active_document = {"path": e.path, "title": e.title, "dirty": False}
                return True, e.path
        return False, f"Unknown entry {path}"

    def browse_os_picker(self, chosen_path: str | None) -> tuple[bool, str]:
        if chosen_path is None:
            return False, "cancelled"
        self.active_document = {"path": chosen_path, "title": Path(chosen_path).name, "dirty": False}
        return True, chosen_path

    def create_from_template(self, template_name: str) -> tuple[bool, str]:
        available = self.list_templates()["templates"]
        if template_name not in available:
            return False, f"Template {template_name!r} is unavailable."
        self.active_document = {"path": None, "title": "Document1", "template": template_name, "dirty": False}
        return True, template_name

    def list_templates(self) -> dict[str, Any]:
        if not self.online_available:
            self.last_failed_remote = "templates"
            return {
                "templates": list(self.local_templates),
                "offlineBanner": "Online templates unavailable; showing local templates.",
                "canRetry": True,
            }
        return {"templates": list(self.local_templates) + list(self.online_templates), "offlineBanner": "", "canRetry": False}

    def retry_remote(self, *, now_online: bool = True) -> dict[str, Any]:
        self.online_available = now_online
        self.remote_error = ""
        target = self.last_failed_remote
        self.last_failed_remote = None
        if target == "shared-with-me":
            return self.list_entries(tab="shared-with-me")
        return self.list_templates()

    def save(self, store_path: Path) -> None:
        payload = {
            "entries": [
                {
                    "path": e.path,
                    "title": e.title,
                    "modified_ts": e.modified_ts,
                    "pinned": e.pinned,
                    "favorite": e.favorite,
                    "shared": e.shared,
                    "exists_on_disk": e.exists_on_disk,
                }
                for e in self.entries
            ]
        }
        store_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".mru-", suffix=".tmp", dir=str(store_path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            os.replace(tmp, store_path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    @classmethod
    def load(cls, store_path: Path) -> "HomeNewOpenModel":
        raw = json.loads(store_path.read_text(encoding="utf-8"))
        entries = [RecentEntry(**item) for item in raw.get("entries", [])]
        return cls(entries)


class DocumentLifecycleModel:
    """Info, Save, Save As, Share, Close, Manage Document recovery, and Protected View policy."""

    def __init__(
        self,
        *,
        path: str | None = None,
        fmt: str = ".docx",
        dirty: bool = False,
        state: str = "saved",
        pv_policy_blocks_edit: bool = False,
        pv_policy_blocks_print: bool = False,
        signed_in: bool = False,
        is_cloud_backed: bool = False,
        recovery_copies: list[str] | None = None,
    ) -> None:
        self.path = path
        self.format = fmt
        self.format_id = DEFAULT_FORMAT_BY_EXT.get(fmt, "word-document-docx")
        self.dirty = dirty
        self.is_open = True
        self.comparison_copies: list[str] = []
        self.state = state  # one of DOCUMENT_STATES or "unsaved"
        self.pv_banner_dismissed = False
        self.pv_policy_blocks_edit = pv_policy_blocks_edit
        self.pv_policy_blocks_print = pv_policy_blocks_print
        self.pv_printing_enabled = state != "protected-view"
        self.signed_in = signed_in
        self.is_cloud_backed = is_cloud_backed
        self.properties: dict[str, Any] = {
            "title": "Untitled",
            "tags": "",
            "comments": "",
            "author": "Author",
            "size": "14 KB",
            "pages": 1,
            "words": 120,
            "total-editing-time": "5 Minutes",
            "last-modified-by": "Author",
        }
        self.recovery_copies: list[str] = list(recovery_copies or [])
        self.opened_recoveries: list[str] = []
        self.versions: list[dict[str, str]] = (
            [{"id": "v1", "label": "Initial saved version"}] if path else []
        )
        self.inspection_findings: list[str] = ["comments", "document-properties"]
        self.saved_files: dict[str, dict[str, Any]] = {}
        if path:
            self.saved_files[path] = {"format": fmt, "content": "previous-content"}
        self.shared_links: list[str] = []
        self.mail_handoffs: list[dict[str, str]] = []
        self.current_folder: str = "/Documents/Reports"
        self.created_folders: list[str] = []
        self.last_notice: str = ""

    def disabled_nav(self) -> set[str]:
        if self.state == "protected-view":
            return {"word.backstage.save-as", "word.backstage.share", "word.backstage.export"}
        if self.state == "final":
            return {"word.backstage.save"}
        return set()

    def dismiss_protected_view_banner(self) -> None:
        """Dismissing the shell banner NEVER enables editing or printing."""
        self.pv_banner_dismissed = True

    def enable_editing_from_info(self) -> tuple[bool, str]:
        if self.state != "protected-view":
            return True, "Document is already editable."
        if self.pv_policy_blocks_edit:
            self.last_notice = "Editing is blocked by document Protected View policy."
            return False, self.last_notice
        self.state = "saved" if self.path else "unsaved"
        self.pv_printing_enabled = True
        return True, "Editing enabled."

    def enable_printing_from_print(self) -> tuple[bool, str]:
        """Consults document-level policy even after banner dismissal; NEVER grants editing permission."""
        if self.state != "protected-view":
            return True, "Printing is already enabled."
        if self.pv_policy_blocks_print:
            self.last_notice = "Printing is blocked by document Protected View policy."
            return False, self.last_notice
        self.pv_printing_enabled = True
        return True, "Printing enabled (editing remains restricted in Protected View)."

    def edit_property(self, key: str, value: str) -> tuple[bool, str]:
        if key in READONLY_PROPERTIES:
            return False, f"Property {key!r} is read-only."
        if key not in EDITABLE_PROPERTIES:
            return False, f"Unknown property {key!r}."
        if self.state in ("protected-view", "final"):
            return False, f"Cannot edit property {key!r} while document is {self.state}."
        self.properties[key] = value
        self.dirty = True
        return True, value

    def mark_as_final(self) -> tuple[bool, str]:
        if self.state == "protected-view":
            return False, "Unavailable in Protected View."
        self.state = "final"
        return True, "Document marked as final."

    def edit_anyway(self) -> tuple[bool, str]:
        if self.state != "final":
            return False, "Document is not marked as final."
        self.state = "saved" if self.path else "unsaved"
        return True, "Editing resumed."

    def inspect_document(self, *, remove_categories: list[str] | None = None) -> dict[str, Any]:
        found = list(self.inspection_findings)
        removed: list[str] = []
        if remove_categories:
            for cat in remove_categories:
                if cat in self.inspection_findings:
                    self.inspection_findings.remove(cat)
                    removed.append(cat)
        return {"found": found, "removed": removed, "remaining": list(self.inspection_findings)}

    def open_version_history(self) -> tuple[bool, list[dict[str, str]] | str]:
        if not self.path:
            return False, "Version History is unavailable until the document is saved."
        return True, list(self.versions)

    def restore_version(
        self,
        version_id: str,
        *,
        save_current_first: bool = True,
        open_as_comparison: bool = False,
        write_error: str | None = None,
    ) -> tuple[bool, str]:
        if not any(v["id"] == version_id for v in self.versions):
            return False, f"Version {version_id!r} not found."
        if open_as_comparison:
            self.comparison_copies.append(version_id)
            return True, f"Opened comparison copy of {version_id} without discarding unsaved work."
        if self.dirty:
            if not save_current_first:
                return False, "Unsaved changes must be saved or opened as comparison before restoring."
            ok_save, reason = self.save(write_error=write_error)
            if not ok_save:
                return False, f"Cannot restore {version_id}: {reason}"
        return True, f"Restored {version_id}"

    def list_recovery_copies(self) -> dict[str, Any]:
        if not self.recovery_copies:
            return {"copies": [], "state": "empty", "notice": "No unsaved documents to recover."}
        return {"copies": list(self.recovery_copies), "state": "ready", "notice": ""}

    def recover_unsaved_document(self, copy_name: str) -> tuple[bool, str]:
        if copy_name not in self.recovery_copies:
            return False, f"Recovery copy {copy_name!r} not found."
        self.opened_recoveries.append(copy_name)
        return True, copy_name

    def delete_all_unsaved_documents(self, *, confirmed: bool) -> tuple[bool, str]:
        if not confirmed:
            self.last_notice = "Cancelled deleting unsaved recovery copies."
            return False, self.last_notice
        count = len(self.recovery_copies)
        self.recovery_copies.clear()
        return True, f"Deleted {count} unsaved recovery copies."

    def navigate_up(self) -> tuple[bool, str]:
        parent = str(Path(self.current_folder).parent).replace("\\", "/")
        if parent == self.current_folder:
            return False, "Already at root folder."
        self.current_folder = parent
        return True, self.current_folder

    def create_new_folder(self, name: str) -> tuple[bool, str]:
        cleaned = name.strip()
        if not cleaned or any(ch in INVALID_FILENAME_CHARS for ch in cleaned):
            return False, f"Invalid folder name {name!r}."
        full = f"{self.current_folder.rstrip('/')}/{cleaned}"
        self.created_folders.append(full)
        self.current_folder = full
        return True, full

    def save(self, *, write_error: str | None = None, confirm_overwrite_recommended: bool = False) -> tuple[bool, str]:
        if self.state == "protected-view":
            return False, "Save is disabled in Protected View."
        if self.state == "final":
            return False, "Save is disabled while Marked as Final; click Edit Anyway first."
        if not self.path:
            return False, "route:word.backstage.save-as"
        if self.state == "read-only":
            return False, "Read-only file cannot be overwritten; route:word.backstage.save-as"
        if self.state == "read-only-recommended" and not confirm_overwrite_recommended:
            return False, "Read-only recommended: confirm overwrite or route:word.backstage.save-as"
        if write_error:
            self.last_notice = f"Save failed: {write_error}"
            return False, self.last_notice
        self.saved_files[self.path] = {"format": self.format, "formatId": self.format_id, "content": "updated-content"}
        self.dirty = False
        return True, self.path

    def save_as(
        self,
        filename: str,
        *,
        fmt: str = ".docx",
        format_id: str | None = None,
        target_readonly: bool = False,
        overwrite_confirmed: bool = False,
        format_loss_confirmed: bool = True,
        write_error: str | None = None,
        cancelled: bool = False,
    ) -> dict[str, Any]:
        if self.state == "protected-view":
            return {"ok": False, "reason": "Save As is disabled in Protected View."}
        if cancelled:
            return {"ok": False, "reason": "cancelled"}
        cleaned = filename.strip()
        if not cleaned or any(ch in INVALID_FILENAME_CHARS for ch in cleaned):
            return {"ok": False, "reason": f"Invalid filename {filename!r}."}
        resolved_id = format_id if format_id is not None else DEFAULT_FORMAT_BY_EXT.get(fmt)
        if not resolved_id or resolved_id not in SAVE_AS_FORMATS:
            return {"ok": False, "reason": f"Unsupported Save As format {format_id or fmt!r}."}
        meta = SAVE_AS_FORMATS[resolved_id]
        ext = str(meta["ext"])
        is_lossy = bool(meta["lossy"])
        if target_readonly:
            return {"ok": False, "reason": "Destination folder is read-only."}
        full_path = f"{self.current_folder.rstrip('/')}/{cleaned}{'' if cleaned.endswith(ext) else ext}"
        if full_path in self.saved_files and not overwrite_confirmed:
            return {"ok": False, "reason": "name-conflict", "prompt": "Replace existing file or Cancel?"}
        if is_lossy and not format_loss_confirmed:
            return {"ok": False, "reason": "format-loss-warning", "prompt": f"Saving as {resolved_id} may lose formatting."}
        if write_error:
            self.last_notice = f"Save As failed: {write_error}"
            return {"ok": False, "reason": self.last_notice}
        # Only update active document path and clean flag AFTER write succeeds.
        self.saved_files[full_path] = {"format": ext, "formatId": resolved_id, "content": "saved-as-content"}
        self.path = full_path
        self.format = ext
        self.format_id = resolved_id
        self.dirty = False
        self.state = "saved"
        return {"ok": True, "path": full_path, "format": ext, "formatId": resolved_id, "warningShown": is_lossy}

    def close(
        self,
        *,
        prompt_choice: str | None = None,
        save_write_error: str | None = None,
        save_as_cancelled: bool = False,
        save_as_filename: str | None = None,
        save_as_overwrite_confirmed: bool = False,
    ) -> dict[str, Any]:
        if not self.dirty:
            self.is_open = False
            return {"closed": True, "reason": "clean"}
        if prompt_choice is None:
            return {"closed": False, "reason": "unsaved-changes-prompt", "choices": ("Save", "Don't Save", "Cancel")}
        if prompt_choice == "Cancel":
            return {"closed": False, "reason": "cancelled"}
        if prompt_choice == "Don't Save":
            self.is_open = False
            return {"closed": True, "reason": "discarded"}
        if prompt_choice == "Save":
            if self.path and self.state not in ("read-only", "read-only-recommended"):
                ok, reason = self.save(write_error=save_write_error)
                if not ok:
                    return {"closed": False, "reason": reason}
                self.is_open = False
                return {"closed": True, "reason": "saved", "path": self.path}
            if save_as_cancelled or not save_as_filename:
                return {"closed": False, "reason": "save-as-cancelled"}
            res = self.save_as(
                save_as_filename,
                write_error=save_write_error,
                overwrite_confirmed=save_as_overwrite_confirmed,
            )
            if not res["ok"]:
                return {"closed": False, "reason": res["reason"]}
            self.is_open = False
            return {"closed": True, "reason": "saved-as", "path": res["path"]}
        return {"closed": False, "reason": f"Unknown prompt choice {prompt_choice!r}"}

    def share_copy_link(self) -> tuple[bool, str]:
        if self.state == "protected-view":
            return False, "Share is disabled in Protected View."
        if not self.signed_in:
            return False, "Sign in to share a cloud link."
        if not self.is_cloud_backed or not self.path:
            return False, "Save to Cloud before copying a share link."
        link = f"https://cloud.rizonesoft.invalid/share/{Path(self.path).name}"
        self.shared_links.append(link)
        return True, link

    def revoke_shared_link(self, link: str) -> tuple[bool, str]:
        if link not in self.shared_links:
            return False, "Link not found in Manage Access."
        self.shared_links.remove(link)
        return True, "revoked"

    def share_email(
        self,
        mode: str,
        *,
        cancelled: bool = False,
        provider_error: str | None = None,
    ) -> tuple[bool, str]:
        if self.state == "protected-view":
            return False, "Share is disabled in Protected View."
        if mode in ("send-as-internet-fax", "present-online"):
            return False, f"{mode} is not supported; use PDF export or local screen-sharing."
        if cancelled:
            return False, "cancelled"
        if provider_error:
            return False, f"Mail handoff failed: {provider_error}"
        if mode == "send-a-link":
            return self.share_copy_link()
        fmt_map = {"send-as-attachment": self.format, "send-as-pdf": ".pdf", "send-as-xps": ".xps"}
        if mode not in fmt_map:
            return False, f"Unknown email share mode {mode!r}"
        self.mail_handoffs.append({"mode": mode, "format": fmt_map[mode], "source": self.path or "Untitled"})
        return True, fmt_map[mode]


class PrintAndExportModel:
    """Print preview, settings/job agreement, refusal paths, and PDF/XPS/Change File Type export."""

    def __init__(
        self,
        doc: DocumentLifecycleModel,
        *,
        total_pages: int = 5,
        printers: list[str] | None = None,
        printer_online: bool = True,
        has_selection: bool = False,
        selected_content: str | None = None,
        selection_page: int | None = None,
    ) -> None:
        self.doc = doc
        self.total_pages = max(1, total_pages)
        self.printers = list(printers if printers is not None else ["Microsoft Print to PDF"])
        self.selected_printer = self.printers[0] if self.printers else ""
        self.printer_online = printer_online
        self.selected_content = selected_content
        self.selection_page = selection_page
        self.has_selection = bool(selected_content) if selected_content is not None else has_selection
        self.copies: int = 1
        self.print_what: str = "print-all-pages"
        self.page_range_expr: str = ""
        self.orientation: str = "portrait"
        self.page_size: str = "Letter"
        self.two_sided: str = "print-one-sided"
        self.collation: str = "collated"
        self.margins: str = "normal"
        self.pages_per_sheet: int = 1
        self.preview_index: int = 0
        self.preview_page: int = 1
        self.preview_zoom: int = 75
        self.submitted_jobs: list[dict[str, Any]] = []
        self.exported_files: dict[str, dict[str, Any]] = {}

    def _parse_page_range(self, expr: str) -> tuple[bool, range | list[int] | str]:
        cleaned = expr.strip()
        if not cleaned:
            return True, range(1, self.total_pages + 1)
        pages: list[int] = []
        for part in cleaned.split(","):
            part = part.strip()
            if "-" in part:
                bits = part.split("-")
                if len(bits) != 2 or not (bits[0].isascii() and bits[0].isdigit()) or not (bits[1].isascii() and bits[1].isdigit()):
                    return False, f"Invalid page range {expr!r}"
                start, end = int(bits[0]), int(bits[1])
                if start < 1 or end > self.total_pages or start > end:
                    return False, f"Page range {start}-{end} is out of bounds (1..{self.total_pages})"
                pages.extend(range(start, end + 1))
            elif part.isascii() and part.isdigit():
                p = int(part)
                if p < 1 or p > self.total_pages:
                    return False, f"Page {p} is out of bounds (1..{self.total_pages})"
                pages.append(p)
            else:
                return False, f"Invalid page specification {expr!r}"
        return True, pages

    def _validate_selection(self) -> tuple[bool, str]:
        if not self.has_selection or not self.selected_content:
            return False, "Print Selection is disabled when no text is selected."
        if (
            self.selection_page is None
            or isinstance(self.selection_page, bool)
            or not isinstance(self.selection_page, int)
            or not (1 <= self.selection_page <= self.total_pages)
        ):
            return False, f"Selection page {self.selection_page!r} is out of bounds (1..{self.total_pages})."
        return True, ""

    def _selected_pages(self) -> tuple[bool, range | list[int] | str]:
        if self.print_what == "print-selection":
            ok, reason = self._validate_selection()
            if not ok:
                return False, reason
            assert isinstance(self.selection_page, int)
            return True, [self.selection_page]
        if self.print_what == "print-all-pages":
            return True, range(1, self.total_pages + 1)
        if self.print_what == "print-current-page":
            return True, [self.preview_page]
        if self.print_what == "only-print-odd-pages":
            return True, range(1, self.total_pages + 1, 2)
        if self.print_what == "only-print-even-pages":
            return True, range(2, self.total_pages + 1, 2)
        return self._parse_page_range(self.page_range_expr)

    def set_copies(self, value: Any) -> tuple[bool, str]:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return False, f"Copies must be an integer >= 1, got {value!r}"
        self.copies = value
        return True, str(value)

    def set_page_range(self, expr: str) -> tuple[bool, str]:
        ok, res = self._parse_page_range(expr)
        if not ok or not isinstance(res, (list, range)) or len(res) == 0:
            return False, str(res)
        self.page_range_expr = expr.strip()
        self.print_what = "custom-print" if self.page_range_expr else "print-all-pages"
        self.preview_index = 0
        self.preview_page = res[0]
        return True, self.page_range_expr

    def set_print_what(self, choice: str) -> tuple[bool, str]:
        displayed_page = self.preview_state()["currentPage"]
        if choice == "print-selection":
            ok, reason = self._validate_selection()
            if not ok:
                return False, reason
            assert isinstance(self.selection_page, int)
            self.print_what = choice
            self.page_range_expr = ""
            self.preview_index = 0
            self.preview_page = self.selection_page
            return True, choice
        self.print_what = choice
        if choice != "custom-print":
            self.page_range_expr = ""
        if choice == "print-current-page":
            self.preview_index = 0
            self.preview_page = displayed_page
            return True, choice
        ok, seq = self._selected_pages()
        if ok and isinstance(seq, (list, range)) and len(seq) > 0:
            self.preview_index = 0
            self.preview_page = seq[0]
        return True, choice

    def preview_state(self) -> dict[str, Any]:
        ok, pages = self._selected_pages()
        page_seq: range | list[int] = pages if ok and isinstance(pages, (list, range)) else range(1, self.total_pages + 1)
        idx = max(0, min(self.preview_index, len(page_seq) - 1)) if len(page_seq) > 0 else 0
        current = page_seq[idx] if len(page_seq) > 0 else self.preview_page
        return {
            "currentPage": current,
            "canPrevious": idx > 0,
            "canNext": idx < len(page_seq) - 1,
            "zoomPercent": self.preview_zoom,
            "printWhat": self.print_what,
            "selectedContent": self.selected_content if self.print_what == "print-selection" else None,
            "orientation": self.orientation,
            "pageSize": self.page_size,
            "twoSided": self.two_sided,
            "collation": self.collation,
            "pages": page_seq,
            "copies": self.copies,
            "pagesPerSheet": self.pages_per_sheet,
            "margins": self.margins,
        }

    def step_preview(self, delta: int) -> bool:
        ok, pages = self._selected_pages()
        page_seq: range | list[int] = pages if ok and isinstance(pages, (list, range)) else range(1, self.total_pages + 1)
        if len(page_seq) == 0:
            return False
        next_idx = self.preview_index + delta
        if not (0 <= next_idx < len(page_seq)):
            return False
        self.preview_index = next_idx
        self.preview_page = page_seq[next_idx]
        return True

    def set_preview_zoom(self, pct: int) -> int:
        self.preview_zoom = max(10, min(500, pct))
        return self.preview_zoom

    def zoom_to_page(self) -> int:
        self.preview_zoom = 75
        return self.preview_zoom

    def submit_print(self) -> tuple[bool, dict[str, Any] | str]:
        if self.doc.state == "protected-view" and not self.doc.pv_printing_enabled:
            return False, "Protected View blocks printing until Enable Printing is approved."
        if not self.printers or not self.selected_printer:
            return False, "No printer installed."
        if not self.printer_online:
            return False, f"Printer {self.selected_printer!r} is offline."
        ok, pages = self._selected_pages()
        if not ok or not isinstance(pages, (list, range)):
            return False, str(pages)
        job = {
            "printer": self.selected_printer,
            "copies": self.copies,
            "printWhat": self.print_what,
            "selectedContent": self.selected_content if self.print_what == "print-selection" else None,
            "pages": pages,
            "orientation": self.orientation,
            "pageSize": self.page_size,
            "twoSided": self.two_sided,
            "collation": self.collation,
            "margins": self.margins,
            "pagesPerSheet": self.pages_per_sheet,
        }
        self.submitted_jobs.append(job)
        return True, job

    def export_pdf_xps(
        self,
        dest_path: str,
        *,
        fmt: str = ".pdf",
        overwrite_confirmed: bool = False,
        cancelled: bool = False,
        write_error: str | None = None,
    ) -> dict[str, Any]:
        """Exports PDF/XPS while keeping the original document active and unchanged."""
        if self.doc.state == "protected-view":
            return {"ok": False, "reason": "Export is disabled in Protected View."}
        if cancelled:
            return {"ok": False, "reason": "cancelled"}
        if fmt not in (".pdf", ".xps"):
            return {"ok": False, "reason": f"Unsupported export format {fmt!r}"}
        if dest_path in self.exported_files and not overwrite_confirmed:
            return {"ok": False, "reason": "name-conflict"}
        if write_error:
            return {"ok": False, "reason": f"Export failed: {write_error}"}
        self.exported_files[dest_path] = {"format": fmt, "source": self.doc.path}
        return {"ok": True, "path": dest_path, "format": fmt, "activeDocumentPath": self.doc.path}

    def change_file_type(
        self,
        filename: str,
        *,
        fmt: str,
        overwrite_confirmed: bool = False,
        format_loss_confirmed: bool = True,
        cancelled: bool = False,
        write_error: str | None = None,
    ) -> dict[str, Any]:
        return self.doc.save_as(
            filename,
            fmt=fmt,
            overwrite_confirmed=overwrite_confirmed,
            format_loss_confirmed=format_loss_confirmed,
            cancelled=cancelled,
            write_error=write_error,
        )


class AccountAndOptionsStore:
    """Shared persisted store for Account theme selector and Options dialog (with rollback and app registration)."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self.persisted: dict[str, Any] = {
            "officeTheme": "use-system-setting",
            "officeBackground": "no-background",
            "displayShowWhiteSpace": True,
            "proofingCheckSpellingAsYouType": True,
            "saveAutoRecoverMinutes": 10,
        }
        if store_path.is_file():
            self.persisted.update(json.loads(store_path.read_text(encoding="utf-8")))
        self.dialog_open = False
        self.active_tab = "word.options.general"
        self.staged: dict[str, Any] | None = None
        self.app_categories: dict[str, list[str]] = {
            "word": [
                "general",
                "display",
                "proofing",
                "save",
                "language",
                "accessibility",
                "advanced",
                "customize-ribbon",
                "quick-access-toolbar",
                "add-ins",
                "trust-center",
            ]
        }
        self.last_error: str = ""

    def _write_persisted(self, payload: dict[str, Any], *, simulate_write_error: str | None = None) -> tuple[bool, str]:
        if simulate_write_error:
            self.last_error = simulate_write_error
            return False, simulate_write_error
        tmp: str | None = None
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".opts-", suffix=".tmp", dir=str(self.store_path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            os.replace(tmp, self.store_path)
        except OSError as exc:
            self.last_error = str(exc)
            return False, self.last_error
        finally:
            if tmp:
                Path(tmp).unlink(missing_ok=True)
        self.persisted = dict(payload)
        self.last_error = ""
        return True, "saved"

    def set_theme_from_account(self, choice: str, *, os_dark: bool = False) -> tuple[bool, str]:
        if choice not in VALID_THEME_PREFS:
            return False, f"Invalid theme choice {choice!r}"
        updated = dict(self.persisted)
        updated["officeTheme"] = choice
        ok, msg = self._write_persisted(updated)
        if not ok:
            return False, msg
        resolved = resolve_theme_preference(choice, os_scheme="dark" if os_dark else "light", forced_colors=False)
        return True, resolved["activeTheme"]

    def get_account_theme(self) -> str:
        return str(self.persisted["officeTheme"])

    def open_options(self, *, initial_tab: str = "word.options.general") -> None:
        self.dialog_open = True
        self.active_tab = initial_tab
        self.staged = dict(self.persisted)

    def stage_setting(self, key: str, value: Any, *, tab: str | None = None) -> None:
        if not self.dialog_open or self.staged is None:
            raise RuntimeError("Options dialog is not open.")
        if tab:
            self.active_tab = tab
        if key == "officeTheme" and value not in VALID_THEME_PREFS:
            raise ValueError(f"Invalid theme {value!r}")
        self.staged[key] = value

    def commit_options(self, *, simulate_write_error: str | None = None) -> tuple[bool, str]:
        if not self.dialog_open or self.staged is None:
            return False, "Options dialog is not open."
        ok, msg = self._write_persisted(self.staged, simulate_write_error=simulate_write_error)
        if not ok:
            return False, msg
        self.dialog_open = False
        self.staged = None
        return True, "committed"

    def cancel_options(self) -> None:
        self.dialog_open = False
        self.staged = None

    def register_app_categories(self, app: str, app_specific: list[str]) -> list[str]:
        merged = list(SHARED_OPTIONS_CATEGORIES)
        insert_list = [cat for cat in app_specific if cat not in merged]
        merged[1:1] = insert_list
        self.app_categories[app] = merged
        return list(merged)

    @staticmethod
    def shell_account_flyout(*, signed_in: bool, user_name: str = "") -> dict[str, Any]:
        if signed_in:
            return {
                "state": "signed-in",
                "user": user_name or "Local User",
                "actions": ["Switch account", "Sign out", "Account settings"],
                "destination": "word.backstage.account",
            }
        return {
            "state": "signed-out",
            "user": "Local profile",
            "actions": ["Sign in", "Account settings"],
            "destination": "word.backstage.account",
        }


def _has_exact_id(text: str, identifier: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_.-]){re.escape(identifier)}(?![A-Za-z0-9_.-])", text))


def validate_backstage_spec(
    spec_text: str,
    chrome_records: list[dict],
    backstage_records: list[dict],
    states_records: list[dict],
    options_records: list[dict],
    tokens_data: dict,
) -> list[str]:
    """Determinate validation of design/SPEC.md Backstage chapter against all pinned Backstage & Options inventories."""
    problems: list[str] = []
    match = re.search(r"(?m)^## Backstage\s*$", spec_text)
    if not match:
        return ["design/SPEC.md: missing '## Backstage' chapter heading"]
    chapter = spec_text[match.end() :]
    next_h2 = re.search(r"\n## (?!#)", chapter)
    if next_h2:
        chapter = chapter[: next_h2.start()]

    # 1. Required subsections.
    for heading in REQUIRED_SUBSECTIONS:
        if not re.search(rf"(?m)^{re.escape(heading)}\s*$", chapter):
            problems.append(f"design/SPEC.md Backstage chapter: missing subsection {heading!r}")

    # 2. All 6 shell.backstage.* records match manifest and are cited exactly.
    shell_bs_seen: dict[str, str] = {}
    for r in chrome_records:
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"].startswith("shell.backstage."):
            rid, rkind = r["id"], r.get("kind")
            if rid in shell_bs_seen:
                problems.append(f"shell/chrome.json: duplicate record id {rid!r}")
                continue
            if not isinstance(rkind, str) or SHELL_BACKSTAGE_RECORDS.get(rid) != rkind:
                problems.append(f"shell/chrome.json: unmapped or mismatched record {rid!r} ({rkind!r})")
                continue
            shell_bs_seen[rid] = rkind
    missing_shell = sorted(set(SHELL_BACKSTAGE_RECORDS) - set(shell_bs_seen))
    if missing_shell:
        problems.append(f"shell/chrome.json: missing {len(missing_shell)} shell.backstage.* record(s), first: {missing_shell[0]!r}")
    for sid in sorted(SHELL_BACKSTAGE_RECORDS):
        if not _has_exact_id(chapter, sid):
            problems.append(f"design/SPEC.md Backstage chapter: missing exact citation for {sid}")

    # 3. All 12 Word top-level Backstage nav entries in order with KeyTips.
    last_pos = -1
    for nav_id, keytip in NAV_ORDER:
        row_match = re.search(rf"(?m)^\|[^\n]*`{re.escape(nav_id)}`[^\n]*$", chapter)
        if not row_match:
            problems.append(f"design/SPEC.md Backstage chapter: missing nav table row for {nav_id}")
            continue
        if row_match.start() < last_pos:
            problems.append(f"design/SPEC.md Backstage chapter: nav entry {nav_id} is out of inventory order")
        last_pos = row_match.start()
        if f"`{keytip}`" not in row_match.group(0):
            problems.append(f"design/SPEC.md Backstage chapter: nav entry {nav_id} missing KeyTip `{keytip}`")

    # 4. Every inventory record must match the independent static manifests (295 Backstage, 429 Options) with zero duplicates.
    allowed_pages = {nav_id.split(".")[2] for nav_id, _ in NAV_ORDER}
    bs_seen: dict[str, str] = {}
    for r in backstage_records:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not isinstance(r.get("kind"), str):
            problems.append("word/backstage.json: malformed record missing string id or kind")
            continue
        rid, rkind = r["id"], r["kind"]
        parts = rid.split(".")
        if len(parts) < 3 or parts[0] != "word" or parts[1] != "backstage" or parts[2] not in allowed_pages:
            problems.append(f"word/backstage.json: unmapped record {rid!r}")
            continue
        if rid in bs_seen:
            problems.append(f"word/backstage.json: duplicate record id {rid!r}")
            continue
        if WORD_BACKSTAGE_RECORDS.get(rid) != rkind:
            problems.append(f"word/backstage.json: unmapped or mismatched record {rid!r} ({rkind!r})")
            continue
        bs_seen[rid] = rkind
    missing_bs = sorted(set(WORD_BACKSTAGE_RECORDS) - set(bs_seen))
    if missing_bs:
        problems.append(f"word/backstage.json: missing {len(missing_bs)} manifest record(s), first: {missing_bs[0]!r}")
    if len(backstage_records) != 295 or len(bs_seen) != 295:
        problems.append(f"word/backstage.json: expected 295 valid mapped records, got {len(bs_seen)}/{len(backstage_records)}")

    allowed_states = set(DOCUMENT_STATES)
    st_seen: dict[str, str] = {}
    for r in states_records:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not isinstance(r.get("captureState"), str):
            problems.append("word/backstage-states.json: malformed record missing string id or captureState")
            continue
        rid = r["id"]
        cstate = r["captureState"]
        state_root = f"word.backstage.states.{cstate}"
        if cstate not in allowed_states or not (rid == state_root or rid.startswith(state_root + ".")):
            problems.append(f"word/backstage-states.json: unmapped state {cstate!r} on record {rid!r}")
            continue
        if rid in st_seen:
            problems.append(f"word/backstage-states.json: duplicate record id {rid!r}")
            continue
        if WORD_BACKSTAGE_STATE_RECORDS.get(rid) != cstate:
            problems.append(f"word/backstage-states.json: unmapped or mismatched record {rid!r} ({cstate!r})")
            continue
        st_seen[rid] = cstate
    missing_st = sorted(set(WORD_BACKSTAGE_STATE_RECORDS) - set(st_seen))
    if missing_st:
        problems.append(f"word/backstage-states.json: missing {len(missing_st)} manifest record(s), first: {missing_st[0]!r}")
    if len(states_records) != 1363 or len(st_seen) != 1363:
        problems.append(f"word/backstage-states.json: expected 1363 valid mapped records, got {len(st_seen)}/{len(states_records)}")
    st_ids = set(st_seen)

    if len(options_records) != 429:
        problems.append(f"word/options.json: expected 429 records, got {len(options_records)}")
    opt_seen: dict[str, str] = {}
    for r in options_records:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not isinstance(r.get("kind"), str):
            problems.append("word/options.json: malformed record missing string id or kind")
            continue
        rid, rkind = r["id"], r["kind"]
        if rid in opt_seen:
            problems.append(f"word/options.json: duplicate record id {rid!r}")
            continue
        if WORD_OPTIONS_RECORDS.get(rid) != rkind:
            problems.append(f"word/options.json: unmapped or mismatched record {rid!r} ({rkind!r})")
            continue
        opt_seen[rid] = rkind
    missing_opts = sorted(set(WORD_OPTIONS_RECORDS) - set(opt_seen))
    if missing_opts:
        problems.append(f"word/options.json: missing {len(missing_opts)} manifest record(s), first: {missing_opts[0]!r}")

    pinned_setting_ids = set(WORD_OPTIONS_SETTING_OWNERS)
    option_tabs = [r["id"] for r in options_records if isinstance(r, dict) and r.get("kind") == "dialogTab"]
    allowed_tab_prefixes = tuple(f"{tid}." for tid in option_tabs)
    per_tab_settings: dict[str, int] = {tid: 0 for tid in option_tabs}
    seen_setting_ids: set[str] = set()
    setting_count = 0
    for r in options_records:
        if isinstance(r, dict) and r.get("kind") == "setting":
            setting_count += 1
            sid = r.get("id", "")
            if not isinstance(sid, str) or not sid:
                problems.append("word/options.json: setting record missing string id")
                continue
            if sid in seen_setting_ids:
                problems.append(f"word/options.json: duplicate setting id {sid!r}")
                continue
            seen_setting_ids.add(sid)
            owner_tab = next((tid for tid, pref in zip(option_tabs, allowed_tab_prefixes) if sid.startswith(pref)), None)
            if owner_tab is None or sid not in pinned_setting_ids:
                problems.append(f"word/options.json: unmapped setting {sid!r} has no documented consumer or owner")
            else:
                per_tab_settings[owner_tab] += 1
    missing_settings = sorted(pinned_setting_ids - seen_setting_ids)
    if missing_settings:
        problems.append(
            f"word/options.json: missing {len(missing_settings)} pinned setting(s) from manifest, first: {missing_settings[0]!r}"
        )
    if setting_count != 253 or "253" not in chapter:
        problems.append("design/SPEC.md Backstage chapter: must account for all 253 Word Options settings")

    # 5. All 8 document states and key overrides from word/backstage-states.json exist in inventory AND chapter.
    for state in DOCUMENT_STATES:
        region_id = f"word.backstage.states.{state}"
        if region_id not in st_ids:
            problems.append(f"word/backstage-states.json: missing state region {region_id}")
        if not _has_exact_id(chapter, state):
            problems.append(f"design/SPEC.md Backstage chapter: missing document state {state!r}")
    for override in STATE_OVERRIDES:
        if override not in chapter:
            problems.append(f"design/SPEC.md Backstage chapter: missing state override {override!r}")

    # 6. All 11 Word Options dialogTab categories cited in table rows with exact per-category setting count.
    if len(option_tabs) != 11:
        problems.append(f"word/options.json: expected 11 dialogTab categories, got {len(option_tabs)}")
    for tab_id in option_tabs:
        row_match = re.search(rf"(?m)^\|[^\n]*`{re.escape(tab_id)}`[^\n]*$", chapter)
        if not row_match:
            problems.append(f"design/SPEC.md Backstage chapter: missing Options table row for {tab_id}")
        elif f"| {per_tab_settings[tab_id]} |" not in row_match.group(0):
            problems.append(
                f"design/SPEC.md Backstage chapter: Options row for {tab_id} must state {per_tab_settings[tab_id]} settings"
            )

    # 7. Required actionable controls, shortcuts, and documented behavioural contracts.
    for token in REQUIRED_SHORTCUT_IDS + REQUIRED_ACTION_TOKENS:
        if not _has_exact_id(chapter, token):
            problems.append(f"design/SPEC.md Backstage chapter: missing exact citation for {token}")

    for phrase in (
        "Enable Editing",
        "Enable Printing",
        "never grants editing permission",
        "Don't Save",
        "waits for confirmed write success",
        "Replace / Cancel",
        "explicit destructive confirmation",
        "preserves every recovery copy",
        "keeps the original source document active",
        "staging buffer",
        "stays open with an error notice",
        "preserves the previously persisted store intact",
        "discards every staged edit",
        "reads back the same saved choice for all five theme values",
        "160 px",
        "824 x 646",
        "GPL-3.0-or-later",
        "§8",
        "§12",
    ):
        if phrase not in chapter:
            problems.append(f"design/SPEC.md Backstage chapter: missing required contract phrase {phrase!r}")

    # 8. Verify frame geometry at 1920x1032 (matching captured titlebar 939px and Options y=976) and collapsed 600x500.
    fhd = compute_backstage_frame(1920, 1032, tokens_data=tokens_data)
    if (
        fhd["navBar"].width != 160
        or fhd["contentPane"].width != 1760
        or fhd["titlebar"].width != 939
        or fhd["navItems"]["word.backstage.options"].y != 976
    ):
        problems.append(f"compute_backstage_frame(1920, 1032): unexpected geometry {fhd}")
    narrow = compute_backstage_frame(600, 500, tokens_data=tokens_data)
    scrolled = scroll_nav_to_item(narrow, "word.backstage.options")
    if not narrow["navCollapsed"] or not scrolled["reachable"]:
        problems.append("compute_backstage_frame(600, 500): must collapse nav and scroll Options into reachable viewport")

    return problems
