# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Word's context menus and mini toolbars as records, and the rules that hold them (D02 T01 §35).

`python scripts/capture-ui.py --app word --menus` asks Word for the menu of each context of `CONTEXTS`, over content
the capture writes into a document of its own, and reads the menu and the mini toolbar beside it. This module is
the list written by hand that the capture and `scripts/check-inventory.py` are held against, and the rules that
turn what was read into records. It never touches Word.

What is never read, by rule and not by a filter afterwards: the inner button of a split button (it names the colour
last used on this PC), the edit of a combo box and the unnamed drop-downs of a toolbar (the font, a fill), the
entries of a gallery (Paste Options follows the clipboard), the choices of a submenu the list does not name as
fixed (spelling suggestions, synonyms, recent links) and every name in the comments pane. Such a control is
recorded under the label its place gives it (`unnamed`), or as a control without its entries.
"""
from __future__ import annotations

from collections import Counter
import functools
import json
from pathlib import Path
import stat

from word_backstage import ADDRESS, below, slug

WORD_INVENTORY = Path(__file__).resolve().parents[2] / "design" / "inventory" / "word"
CLOSED_RIBBON_TYPES = frozenset({"gallery", "menu", "splitButton"})
# Closed controls whose dynamic entries (clipboard formats, recent documents) are excluded from capture per
# design/inventory/REFERENCE.md; their fixed static choices remain under the ribbon record of the same idMso.
DYNAMIC_CLOSED_CONTROLS = frozenset({"PasteMenu", "InsertLinkGallery"})
NO_COMMAND_REASONS = frozenset({
    "separator",
    "search-box",
    "comment-card-action",
    "copilot-action",
    "ribbon-submenu-choice",
    "context-only-command",
})
# Closed set of context-menu / mini-toolbar labels that Word offers without an idMso in commands.json or ribbon.json.
CONTEXT_ONLY_LABELS = frozenset({
    "Copy Link to Location...",
    "Synonyms",
    "Spelling",
    "Insert",
    "Delete Cells...",
    "Convert to Office Math",
    "Convert All to Office Math",
    "Edit Picture",
    "Save as Picture...",
    "Add Text",
    "Edit Points",
    "Set as Default Shape Style",
    "Edit Hyperlink...",
    "Copy Hyperlink",
    "Remove Hyperlink",
    "Accept Insertion",
    "Reject Insertion",
    "Synonym Suggestions",
    "Spelling Suggestion",
    "Add to Dictionary",
    "Ignore All",
    "See More",
    "Change All",
    "Add to AutoCorrect",
    "Copy as Markdown",
})
# Promised fixed choices under each closed ribbon-linked control's target in design/inventory/word/ribbon.json.
CLOSED_RIBBON_FIXED_CHOICES: dict[str, frozenset[str]] = {
    "BorderStylesGallery": frozenset({"Single solid line, 1/2 pt", "Single solid line, 1/2 pt, Accent 1"}),
    "BordersSelectionGallery": frozenset({"Bottom Border", "Top Border", "Left Border", "Right Border"}),
    "BulletsGalleryWord": frozenset({"None", "Bulleted, Solid Circle", "Bulleted, Hollow Circle"}),
    "FontColorPicker": frozenset({"Automatic", "White, Background 1", "Black, Text 1"}),
    "InsertLinkGallery": frozenset({"Insert Link..."}),
    "NumberingGalleryWord": frozenset({"None", "1, 2, 3 ... ALIGNMENT Left, Number Format: 1."}),
    "ObjectBringForwardMenu": frozenset({"Bring Forward", "Bring to Front", "Bring in Front of Text"}),
    "ObjectSendBackwardMenu": frozenset({"Send Backward", "Send to Back", "Send Behind Text"}),
    "ObjectsGroupMenu": frozenset({"Group", "Ungroup"}),
    "OutlineColorPicker": frozenset({"White, Background 1", "Black, Text 1"}),
    "PasteMenu": frozenset({"Keep Text Only", "Paste Special...", "Set Default Paste..."}),
    "PictureStylesGallery": frozenset({"Simple Frame, White", "Beveled Matte, White"}),
    "QuickStylesGallery": frozenset({"¶ Normal", "¶ No Spacing", "Heading 1", "Heading 2"}),
    "ShadingColorPicker": frozenset({"White, Background 1", "Black, Text 1"}),
    "ShapeFillColorPicker": frozenset({"White, Background 1", "Black, Text 1"}),
    "ShapeStylesGallery": frozenset({"All", "Colored Outline - Black, Dark 1"}),
    "TableDeleteRowsAndColumnsMenuWord": frozenset({"Delete Cells...", "Delete Columns", "Delete Rows", "Delete Table"}),
    "TextHighlightColorPicker": frozenset({"Yellow", "Bright Green", "Turquoise"}),
}

ROOT = "word.menus"
MENU_CLASS = "NetUITWMenuContainer"  # the part of a menu's window that holds its items
GALLERY_CLASS = "NetUIGalleryContainer"  # a gallery in a menu (never walked into), or what holds a gallery submenu
CARD_MENU_CLASS = "NetUIReactSubView"  # what holds the items of the comment card's menu
FRAME_CLASS = "NetUIToolWindow"  # the frame of a menu, and of an open submenu beside or under its item
BOX_CLASSES = frozenset({MENU_CLASS, GALLERY_CLASS, CARD_MENU_CLASS})
PERSONA_CLASS = "NetUIPersona"  # the author's picture on a comment's card: never pressed, never read
IGNORED_WINDOWS = frozenset({"NUIDialog"})  # the Layout Options button a selected picture or shape brings
SEPARATOR = "Separator"
TOOLBAR = "Mini Toolbar"
FOLLOWS = frozenset({"Paste Options", "From Clipboard..."})  # available or not follows the clipboard: no state recorded
READINGS = 6  # how often one context is asked for at most, until two readings in a row agree

# Proofing submenus whose first group holds dynamic words (never name-read) and whose later groups hold fixed
# commands (D02 T01 §42). Each entry describes the exact group layout verified without reading word names, the
# synthetic placeholder recorded for the word group, and (where a word entry is a split button with fixed dropdown
# commands) the exact verified shape required before reading those dropdown command names.
WORDS: dict[str, dict] = {
    "Spelling": {
        "word_group": 0,
        "word_label": "Spelling Suggestion",
        "word_type": "splitButton",
        "word_role": "SplitButton",
        "word_expandable": True,
        "empty_placeholder": None,
        "command_groups": ((1, 3),),
        "suggestion_submenu": {
            "groups": 1,
            "item_role": "MenuItem",
            "expandable": False,
            "count": 4,
        },
    },
    "Synonyms": {
        "word_group": 0,
        "word_label": "Synonym Suggestions",
        "word_type": "gallery",
        "word_role": "ListItem",
        "word_expandable": False,
        "empty_placeholder": ("MenuItem", False, False),
        "command_groups": ((1, 1),),
        "suggestion_submenu": None,
    },
}

# Each context: its id's last part, what a builder calls it, what the capture selects (an action of the launcher),
# the selection in words (`condition`), whether a mini toolbar shows beside the menu, the submenus that hold fixed
# or proofing-structured choices and are opened (every other submenu is recorded closed), and the labels of the
# toolbar's controls that have no name of their own, in order. `card` says the menu is the comment card's own,
# opened from the card's More thread actions button and not from the text.
TEXT_TOOLS = ("Font", "Font Size", "Styles")
CONTEXTS = (
    {"slug": "text-selected", "title": "Text, a word selected", "select": "text-selected",
     "condition": "a word of body text is selected", "toolbar": True, "submenus": ("Synonyms",),
     "unnamed": TEXT_TOOLS},
    {"slug": "text-caret", "title": "Text, a caret in a word", "select": "text-caret",
     "condition": "the caret stands in a word of body text, nothing selected", "toolbar": True,
     "submenus": ("Synonyms",), "unnamed": TEXT_TOOLS},
    {"slug": "table", "title": "Table cell", "select": "table",
     "condition": "the caret stands in a table cell", "toolbar": True, "submenus": ("Synonyms", "Insert"),
     "unnamed": ("Font", "Font Size", "Insert", "Delete")},
    {"slug": "picture", "title": "Picture", "select": "picture",
     "condition": "an inline picture is selected", "toolbar": True,
     "submenus": ("Change Picture", "Wrap Text"), "unnamed": ("Style",)},
    {"slug": "shape", "title": "Shape", "select": "shape",
     "condition": "a drawn shape is selected", "toolbar": True,
     "submenus": ("Bring to Front", "Send to Back", "Wrap Text"), "unnamed": ("Style", "Fill", "Outline")},
    {"slug": "header", "title": "Header", "select": "header",
     "condition": "the caret stands in the page header", "toolbar": True, "submenus": ("Synonyms",),
     "unnamed": TEXT_TOOLS},
    {"slug": "footer", "title": "Footer", "select": "footer",
     "condition": "the caret stands in the page footer", "toolbar": True, "submenus": ("Synonyms",),
     "unnamed": TEXT_TOOLS},
    {"slug": "hyperlink", "title": "Hyperlink", "select": "hyperlink",
     "condition": "the caret stands in a hyperlink", "toolbar": True, "submenus": ("Synonyms",),
     "unnamed": TEXT_TOOLS},
    {"slug": "spelling-error", "title": "Spelling error", "select": "spelling",
     "condition": "the caret stands in a word marked as misspelled", "toolbar": False, "submenus": ("Spelling",),
     "unnamed": ()},
    {"slug": "tracked-change", "title": "Tracked change", "select": "revision",
     "condition": "the caret stands in a tracked insertion", "toolbar": True, "submenus": (),
     "unnamed": TEXT_TOOLS},
    {"slug": "comment", "title": "Comment", "select": "comment", "card": True,
     "condition": "the More thread actions button of a comment's card", "toolbar": False, "submenus": (),
     "unnamed": ()},
)
SELECTIONS = frozenset(c["select"] for c in CONTEXTS)

# What each context must show, written from the live menus of Word 16.0.20527.20150 and reviewed entry by entry:
#   "menu": the items in the menu, each (label, controlType) followed by its states;
#   "toolbar": the controls of the mini toolbar, written the same way;
#   "submenus": for each fixed submenu of the context, its choices, written the same way.
# The states: "disabled" (it is available otherwise), and "checked" or "unchecked" for what carries a tick or is on
# or off (it carries none otherwise). A label of FOLLOWS has no state. Each entry is counted. An item the list does
# not name is recorded and allowed; a named one that is missing, has another type or another state is refused.
SEARCH = ("Type to search and use the up and down arrow keys to navigate", "editBox")  # the menu's search box
REQUIRED: dict = {
    "text-selected": {
        "menu": (
            SEARCH, ("Cut", "button"),
            ("Copy", "button"), ("Paste Options", "gallery"), ("Copy Link to Location...", "button"),
            ("Font...", "button"), ("Paragraph...", "button"), ("Synonyms", "menu"), ("Read Aloud", "button"),
            ("Translate", "button"), ("Link", "splitButton"), ("New Comment", "button"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "unchecked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery"), ("Thesaurus...", "button"),
            ),
        },
    },
    "text-caret": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Copy Link to Location...", "button"), ("Font...", "button"), ("Paragraph...", "button"),
            ("Synonyms", "menu"), ("Read Aloud", "button"), ("Translate", "button"), ("Link", "splitButton"),
            ("New Comment", "button"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "unchecked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery"), ("Thesaurus...", "button"),
            ),
        },
    },
    "table": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Copy Link to Location...", "button"), ("Synonyms", "menu"), ("Read Aloud", "button"),
            ("Translate", "button"), ("Insert", "menu"), ("Delete Cells...", "button"),
            ("Split Cells...", "button"), ("Border Styles", "splitButton"), ("Text Direction...", "button"),
            ("Table Properties...", "button"), ("Link", "splitButton"), ("New Comment", "button"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Bold", "toggleButton", "unchecked"),
            ("Italic", "toggleButton", "unchecked"), ("Center", "toggleButton", "unchecked"),
            ("Text Highlight Color", "splitButton", "unchecked"), ("Font Color", "splitButton"),
            ("Shading", "splitButton"), ("Borders", "splitButton", "unchecked"),
            ("Format Painter", "toggleButton", "unchecked"), ("Insert", "menu"), ("Delete", "menu"),
            ("New Comment", "button"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery"), ("Thesaurus...", "button"),
            ),
            "Insert": (
                ("Insert Columns to the Left", "button"), ("Insert Columns to the Right", "button"),
                ("Insert Rows Above", "button"), ("Insert Rows Below", "button"), ("Insert Cells...", "button"),
            ),
        },
    },
    "picture": {
        "menu": (
            SEARCH, ("Cut", "button"),
            ("Copy", "button"), ("Paste Options", "gallery"), ("Convert to Office Math", "button", "disabled"),
            ("Convert All to Office Math", "button", "disabled"), ("Edit Picture", "button", "disabled"),
            ("Change Picture", "menu"), ("Group", "menu", "disabled"),
            ("Bring to Front", "splitButton", "disabled"), ("Send to Back", "splitButton", "disabled"),
            ("Link", "splitButton"), ("Save as Picture...", "button"), ("Insert Caption...", "button"),
            ("Wrap Text", "menu"), ("View Alt Text...", "button"), ("Size and Position...", "button"),
            ("Format Picture...", "button"),
        ),
        "toolbar": (
            ("Style", "menu"), ("Crop", "toggleButton", "unchecked"),
        ),
        "submenus": {
            "Change Picture": (
                ("This Device...", "button"), ("From Stock Images...", "button"),
                ("From Online Sources...", "button"), ("From Icons...", "button"), ("From Clipboard...", "button"),
            ),
            "Wrap Text": (
                ("In Line with Text", "galleryItem"), ("Square", "galleryItem"), ("Tight", "galleryItem"),
                ("Through", "galleryItem"), ("Top and Bottom", "galleryItem"), ("Behind Text", "galleryItem"),
                ("In Front of Text", "galleryItem"), ("Edit Wrap Points", "galleryItem", "disabled"),
                ("Move with Text", "button", "disabled", "unchecked"),
                ("Fix Position on Page", "button", "disabled", "unchecked"), ("More Layout Options...", "button"),
                ("Set as Default Layout", "button"),
            ),
        },
    },
    "shape": {
        "menu": (
            SEARCH, ("Cut", "button"),
            ("Copy", "button"), ("Paste Options", "gallery"), ("Add Text", "button"),
            ("Edit Points", "button", "unchecked"), ("Group", "menu", "disabled"),
            ("Bring to Front", "splitButton"), ("Send to Back", "splitButton"), ("Link", "splitButton"),
            ("Save as Picture...", "button"), ("Insert Caption...", "button"), ("Wrap Text", "menu"),
            ("View Alt Text...", "button"), ("Set as Default Shape Style", "button"),
            ("More Layout Options...", "button"), ("Format Shape...", "button"),
        ),
        "toolbar": (
            ("Style", "menu"), ("Fill", "menu"), ("Outline", "menu"),
        ),
        "submenus": {
            "Bring to Front": (
                ("Bring to Front", "button"), ("Bring Forward", "button"), ("Bring in Front of Text", "button"),
            ),
            "Send to Back": (
                ("Send to Back", "button"), ("Send Backward", "button"), ("Send Behind Text", "button"),
            ),
            "Wrap Text": (
                ("In Line with Text", "galleryItem"), ("Square", "galleryItem"), ("Tight", "galleryItem"),
                ("Through", "galleryItem"), ("Top and Bottom", "galleryItem"), ("Behind Text", "galleryItem"),
                ("In Front of Text", "galleryItem"), ("Edit Wrap Points", "galleryItem"),
                ("Move with Text", "button", "checked"), ("Fix Position on Page", "button", "unchecked"),
                ("More Layout Options...", "button"), ("Set as Default Layout", "button", "disabled"),
            ),
        },
    },
    "header": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Font...", "button"), ("Paragraph...", "button"), ("Synonyms", "menu"),
            ("Read Aloud", "button", "disabled"), ("Translate", "button"), ("Link", "splitButton"),
            ("New Comment", "button", "disabled"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "unchecked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button", "disabled"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery", "disabled"), ("Thesaurus...", "button"),
            ),
        },
    },
    "footer": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Font...", "button"), ("Paragraph...", "button"), ("Synonyms", "menu"),
            ("Read Aloud", "button", "disabled"), ("Translate", "button"), ("Link", "splitButton"),
            ("New Comment", "button", "disabled"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "unchecked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button", "disabled"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery", "disabled"), ("Thesaurus...", "button"),
            ),
        },
    },
    "hyperlink": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Copy Link to Location...", "button"), ("Edit Hyperlink...", "button"),
            ("Open Hyperlink", "button", "unchecked"), ("Copy Hyperlink", "button"),
            ("Remove Hyperlink", "button"), ("Font...", "button"), ("Paragraph...", "button"),
            ("Synonyms", "menu"), ("Read Aloud", "button"), ("Translate", "button"), ("New Comment", "button"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "checked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button"),
        ),
        "submenus": {
            "Synonyms": (
                ("Synonym Suggestions", "gallery"), ("Thesaurus...", "button"),
            ),
        },
    },
    "spelling-error": {
        "menu": (
            ("Spelling", "menu"), ("Cut", "button", "disabled"), ("Copy", "button", "disabled"),
            ("Paste Options", "gallery"), ("Copy Link to Location...", "button"), ("Read Aloud", "button"),
            ("Translate", "button"), ("Link", "splitButton"), ("New Comment", "button"),
        ),
        "submenus": {
            "Spelling": (
                ("Spelling Suggestion", "splitButton"),
                ("Add to Dictionary", "button"),
                ("Ignore All", "button"),
                ("See More", "button"),
            ),
        },
        "nested_submenus": {
            ("Spelling", "Spelling Suggestion"): (
                ("Read Aloud", "button"),
                ("Change All", "button"),
                ("Add to AutoCorrect", "button"),
                ("AutoCorrect Options...", "button"),
            ),
        },
    },
    "tracked-change": {
        "menu": (
            SEARCH,
            ("Cut", "button", "disabled"), ("Copy", "button", "disabled"), ("Paste Options", "gallery"),
            ("Copy Link to Location...", "button"), ("Accept Insertion", "button"), ("Reject Insertion", "button"),
            ("Track Changes", "button", "unchecked"), ("Link", "splitButton"), ("New Comment", "button"),
        ),
        "toolbar": (
            ("Edit with Copilot", "button", "disabled"), ("Font", "comboBox"), ("Font Size", "comboBox"),
            ("Grow Font", "button"), ("Shrink Font", "button"), ("Format Painter", "toggleButton", "unchecked"),
            ("Bold", "toggleButton", "unchecked"), ("Italic", "toggleButton", "unchecked"),
            ("Underline", "toggleButton", "unchecked"), ("Text Highlight Color", "splitButton", "unchecked"),
            ("Font Color", "splitButton"), ("Bullets", "splitButton", "unchecked"),
            ("Numbering", "splitButton", "unchecked"), ("Styles", "menu"), ("New Comment", "button"),
        ),
    },
    "comment": {
        "menu": (
            ("Link to comment", "button"), ("Resolve thread", "button"), ("Delete thread", "button"),
        ),
    },
}

# Command mapping for every menuItem and control record of design/inventory/word/menus.json, keyed by stable
# record ID (D02 T01 §44). Each entry is either ('idMso', <Word idMso in commands.json or ribbon.json>) or
# ('reason', <one of NO_COMMAND_REASONS>).
COMMANDS: dict[str, tuple[str, str]] = {
    "word.menus.text-selected.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.text-selected.cut": ("idMso", "Cut"),
    "word.menus.text-selected.copy": ("idMso", "Copy"),
    "word.menus.text-selected.paste-options": ("idMso", "PasteMenu"),
    "word.menus.text-selected.separator": ("reason", "separator"),
    "word.menus.text-selected.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.text-selected.separator-2": ("reason", "separator"),
    "word.menus.text-selected.font": ("idMso", "FontDialog"),
    "word.menus.text-selected.paragraph": ("idMso", "ParagraphDialog"),
    "word.menus.text-selected.separator-3": ("reason", "separator"),
    "word.menus.text-selected.synonyms": ("reason", "context-only-command"),
    "word.menus.text-selected.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.text-selected.translate": ("idMso", "Translate"),
    "word.menus.text-selected.separator-4": ("reason", "separator"),
    "word.menus.text-selected.link": ("idMso", "InsertLinkGallery"),
    "word.menus.text-selected.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.text-selected.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.text-selected.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.text-selected.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.text-selected.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.text-selected.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.text-selected.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.text-selected.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.text-selected.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.text-selected.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.text-selected.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.text-selected.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.text-selected.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.text-selected.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.text-selected.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.text-selected.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.text-caret.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.text-caret.cut": ("idMso", "Cut"),
    "word.menus.text-caret.copy": ("idMso", "Copy"),
    "word.menus.text-caret.paste-options": ("idMso", "PasteMenu"),
    "word.menus.text-caret.separator": ("reason", "separator"),
    "word.menus.text-caret.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.text-caret.separator-2": ("reason", "separator"),
    "word.menus.text-caret.font": ("idMso", "FontDialog"),
    "word.menus.text-caret.paragraph": ("idMso", "ParagraphDialog"),
    "word.menus.text-caret.separator-3": ("reason", "separator"),
    "word.menus.text-caret.synonyms": ("reason", "context-only-command"),
    "word.menus.text-caret.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.text-caret.translate": ("idMso", "Translate"),
    "word.menus.text-caret.separator-4": ("reason", "separator"),
    "word.menus.text-caret.link": ("idMso", "InsertLinkGallery"),
    "word.menus.text-caret.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.text-caret.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.text-caret.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.text-caret.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.text-caret.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.text-caret.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.text-caret.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.text-caret.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.text-caret.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.text-caret.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.text-caret.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.text-caret.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.text-caret.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.text-caret.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.text-caret.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.text-caret.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.table.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.table.cut": ("idMso", "Cut"),
    "word.menus.table.copy": ("idMso", "Copy"),
    "word.menus.table.paste-options": ("idMso", "PasteMenu"),
    "word.menus.table.separator": ("reason", "separator"),
    "word.menus.table.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.table.separator-2": ("reason", "separator"),
    "word.menus.table.synonyms": ("reason", "context-only-command"),
    "word.menus.table.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.table.translate": ("idMso", "Translate"),
    "word.menus.table.separator-3": ("reason", "separator"),
    "word.menus.table.insert": ("reason", "context-only-command"),
    "word.menus.table.insert.insert-columns-to-the-left": ("idMso", "TableColumnsInsertLeft"),
    "word.menus.table.insert.insert-columns-to-the-right": ("idMso", "TableColumnsInsertRight"),
    "word.menus.table.insert.insert-rows-above": ("idMso", "TableRowsInsertAboveWord"),
    "word.menus.table.insert.insert-rows-below": ("idMso", "TableRowsInsertBelowWord"),
    "word.menus.table.insert.insert-cells": ("idMso", "TableInsertCellsDialog"),
    "word.menus.table.delete-cells": ("reason", "context-only-command"),
    "word.menus.table.split-cells": ("idMso", "SplitCells"),
    "word.menus.table.separator-4": ("reason", "separator"),
    "word.menus.table.border-styles": ("idMso", "BorderStylesGallery"),
    "word.menus.table.text-direction": ("idMso", "TextDirection"),
    "word.menus.table.table-properties": ("idMso", "TablePropertiesDialog"),
    "word.menus.table.separator-5": ("reason", "separator"),
    "word.menus.table.link": ("idMso", "InsertLinkGallery"),
    "word.menus.table.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.table.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.table.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.table.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.table.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.table.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.table.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.table.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.table.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.table.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.table.mini-toolbar.center": ("idMso", "AlignCenter"),
    "word.menus.table.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.table.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.table.mini-toolbar.shading": ("idMso", "ShadingColorPicker"),
    "word.menus.table.mini-toolbar.borders": ("idMso", "BordersSelectionGallery"),
    "word.menus.table.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.table.mini-toolbar.insert": ("reason", "context-only-command"),
    "word.menus.table.mini-toolbar.delete": ("idMso", "TableDeleteRowsAndColumnsMenuWord"),
    "word.menus.table.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.picture.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.picture.cut": ("idMso", "Cut"),
    "word.menus.picture.copy": ("idMso", "Copy"),
    "word.menus.picture.paste-options": ("idMso", "PasteMenu"),
    "word.menus.picture.separator": ("reason", "separator"),
    "word.menus.picture.convert-to-office-math": ("reason", "context-only-command"),
    "word.menus.picture.convert-all-to-office-math": ("reason", "context-only-command"),
    "word.menus.picture.separator-2": ("reason", "separator"),
    "word.menus.picture.edit-picture": ("reason", "context-only-command"),
    "word.menus.picture.change-picture": ("idMso", "PictureChangeMenu"),
    "word.menus.picture.change-picture.this-device": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.change-picture.from-stock-images": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.change-picture.from-online-sources": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.change-picture.from-icons": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.change-picture.from-clipboard": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.separator-3": ("reason", "separator"),
    "word.menus.picture.group": ("idMso", "ObjectsGroupMenu"),
    "word.menus.picture.bring-to-front": ("idMso", "ObjectBringForwardMenu"),
    "word.menus.picture.send-to-back": ("idMso", "ObjectSendBackwardMenu"),
    "word.menus.picture.separator-4": ("reason", "separator"),
    "word.menus.picture.link": ("idMso", "InsertLinkGallery"),
    "word.menus.picture.separator-5": ("reason", "separator"),
    "word.menus.picture.save-as-picture": ("reason", "context-only-command"),
    "word.menus.picture.separator-6": ("reason", "separator"),
    "word.menus.picture.insert-caption": ("idMso", "CaptionInsert"),
    "word.menus.picture.wrap-text": ("idMso", "TextWrapGallery"),
    "word.menus.picture.wrap-text.in-line-with-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.separator": ("reason", "separator"),
    "word.menus.picture.wrap-text.square": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.tight": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.through": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.top-and-bottom": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.separator-2": ("reason", "separator"),
    "word.menus.picture.wrap-text.behind-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.in-front-of-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.separator-3": ("reason", "separator"),
    "word.menus.picture.wrap-text.edit-wrap-points": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.separator-4": ("reason", "separator"),
    "word.menus.picture.wrap-text.move-with-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.fix-position-on-page": ("reason", "ribbon-submenu-choice"),
    "word.menus.picture.wrap-text.separator-5": ("reason", "separator"),
    "word.menus.picture.wrap-text.more-layout-options": ("idMso", "LayoutOptionsDialogSize"),
    "word.menus.picture.wrap-text.set-as-default-layout": ("idMso", "SetDefaultObjectLayout"),
    "word.menus.picture.separator-7": ("reason", "separator"),
    "word.menus.picture.view-alt-text": ("idMso", "AltTextPaneRibbon"),
    "word.menus.picture.size-and-position": ("idMso", "LayoutOptionsDialogSize"),
    "word.menus.picture.format-picture": ("idMso", "PictureFormatDialog"),
    "word.menus.picture.mini-toolbar.style": ("idMso", "PictureStylesGallery"),
    "word.menus.picture.mini-toolbar.crop": ("idMso", "PictureCropTools"),
    "word.menus.shape.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.shape.cut": ("idMso", "Cut"),
    "word.menus.shape.copy": ("idMso", "Copy"),
    "word.menus.shape.paste-options": ("idMso", "PasteMenu"),
    "word.menus.shape.separator": ("reason", "separator"),
    "word.menus.shape.add-text": ("reason", "context-only-command"),
    "word.menus.shape.edit-points": ("reason", "context-only-command"),
    "word.menus.shape.separator-2": ("reason", "separator"),
    "word.menus.shape.group": ("idMso", "ObjectsGroupMenu"),
    "word.menus.shape.bring-to-front": ("idMso", "ObjectBringForwardMenu"),
    "word.menus.shape.bring-to-front.bring-to-front": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.bring-to-front.bring-forward": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.bring-to-front.bring-in-front-of-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.send-to-back": ("idMso", "ObjectSendBackwardMenu"),
    "word.menus.shape.send-to-back.send-to-back": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.send-to-back.send-backward": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.send-to-back.send-behind-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.separator-3": ("reason", "separator"),
    "word.menus.shape.link": ("idMso", "InsertLinkGallery"),
    "word.menus.shape.separator-4": ("reason", "separator"),
    "word.menus.shape.save-as-picture": ("reason", "context-only-command"),
    "word.menus.shape.separator-5": ("reason", "separator"),
    "word.menus.shape.insert-caption": ("idMso", "CaptionInsert"),
    "word.menus.shape.wrap-text": ("idMso", "TextWrapGallery"),
    "word.menus.shape.wrap-text.in-line-with-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.separator": ("reason", "separator"),
    "word.menus.shape.wrap-text.square": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.tight": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.through": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.top-and-bottom": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.separator-2": ("reason", "separator"),
    "word.menus.shape.wrap-text.behind-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.in-front-of-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.separator-3": ("reason", "separator"),
    "word.menus.shape.wrap-text.edit-wrap-points": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.separator-4": ("reason", "separator"),
    "word.menus.shape.wrap-text.move-with-text": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.fix-position-on-page": ("reason", "ribbon-submenu-choice"),
    "word.menus.shape.wrap-text.separator-5": ("reason", "separator"),
    "word.menus.shape.wrap-text.more-layout-options": ("idMso", "LayoutOptionsDialogSize"),
    "word.menus.shape.wrap-text.set-as-default-layout": ("idMso", "SetDefaultObjectLayout"),
    "word.menus.shape.separator-6": ("reason", "separator"),
    "word.menus.shape.view-alt-text": ("idMso", "AltTextPaneRibbon"),
    "word.menus.shape.set-as-default-shape-style": ("reason", "context-only-command"),
    "word.menus.shape.more-layout-options": ("idMso", "LayoutOptionsDialogSize"),
    "word.menus.shape.format-shape": ("idMso", "ObjectFormatDialog"),
    "word.menus.shape.mini-toolbar.style": ("idMso", "ShapeStylesGallery"),
    "word.menus.shape.mini-toolbar.fill": ("idMso", "ShapeFillColorPicker"),
    "word.menus.shape.mini-toolbar.outline": ("idMso", "OutlineColorPicker"),
    "word.menus.header.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.header.cut": ("idMso", "Cut"),
    "word.menus.header.copy": ("idMso", "Copy"),
    "word.menus.header.paste-options": ("idMso", "PasteMenu"),
    "word.menus.header.separator": ("reason", "separator"),
    "word.menus.header.font": ("idMso", "FontDialog"),
    "word.menus.header.paragraph": ("idMso", "ParagraphDialog"),
    "word.menus.header.separator-2": ("reason", "separator"),
    "word.menus.header.synonyms": ("reason", "context-only-command"),
    "word.menus.header.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.header.translate": ("idMso", "Translate"),
    "word.menus.header.separator-3": ("reason", "separator"),
    "word.menus.header.link": ("idMso", "InsertLinkGallery"),
    "word.menus.header.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.header.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.header.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.header.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.header.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.header.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.header.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.header.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.header.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.header.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.header.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.header.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.header.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.header.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.header.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.header.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.footer.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.footer.cut": ("idMso", "Cut"),
    "word.menus.footer.copy": ("idMso", "Copy"),
    "word.menus.footer.paste-options": ("idMso", "PasteMenu"),
    "word.menus.footer.separator": ("reason", "separator"),
    "word.menus.footer.font": ("idMso", "FontDialog"),
    "word.menus.footer.paragraph": ("idMso", "ParagraphDialog"),
    "word.menus.footer.separator-2": ("reason", "separator"),
    "word.menus.footer.synonyms": ("reason", "context-only-command"),
    "word.menus.footer.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.footer.translate": ("idMso", "Translate"),
    "word.menus.footer.separator-3": ("reason", "separator"),
    "word.menus.footer.link": ("idMso", "InsertLinkGallery"),
    "word.menus.footer.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.footer.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.footer.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.footer.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.footer.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.footer.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.footer.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.footer.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.footer.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.footer.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.footer.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.footer.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.footer.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.footer.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.footer.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.footer.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.hyperlink.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.hyperlink.cut": ("idMso", "Cut"),
    "word.menus.hyperlink.copy": ("idMso", "Copy"),
    "word.menus.hyperlink.paste-options": ("idMso", "PasteMenu"),
    "word.menus.hyperlink.separator": ("reason", "separator"),
    "word.menus.hyperlink.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.hyperlink.separator-2": ("reason", "separator"),
    "word.menus.hyperlink.edit-hyperlink": ("reason", "context-only-command"),
    "word.menus.hyperlink.open-hyperlink": ("idMso", "HyperlinkOpen"),
    "word.menus.hyperlink.copy-hyperlink": ("reason", "context-only-command"),
    "word.menus.hyperlink.remove-hyperlink": ("reason", "context-only-command"),
    "word.menus.hyperlink.separator-3": ("reason", "separator"),
    "word.menus.hyperlink.font": ("idMso", "FontDialog"),
    "word.menus.hyperlink.paragraph": ("idMso", "ParagraphDialog"),
    "word.menus.hyperlink.separator-4": ("reason", "separator"),
    "word.menus.hyperlink.synonyms": ("reason", "context-only-command"),
    "word.menus.hyperlink.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.hyperlink.translate": ("idMso", "Translate"),
    "word.menus.hyperlink.separator-5": ("reason", "separator"),
    "word.menus.hyperlink.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.hyperlink.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.hyperlink.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.hyperlink.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.hyperlink.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.hyperlink.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.hyperlink.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.hyperlink.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.hyperlink.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.hyperlink.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.hyperlink.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.hyperlink.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.hyperlink.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.hyperlink.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.hyperlink.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.hyperlink.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.spelling-error.spelling": ("reason", "context-only-command"),
    "word.menus.spelling-error.separator": ("reason", "separator"),
    "word.menus.spelling-error.cut": ("idMso", "Cut"),
    "word.menus.spelling-error.copy": ("idMso", "Copy"),
    "word.menus.spelling-error.paste-options": ("idMso", "PasteMenu"),
    "word.menus.spelling-error.separator-2": ("reason", "separator"),
    "word.menus.spelling-error.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.spelling-error.separator-3": ("reason", "separator"),
    "word.menus.spelling-error.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.spelling-error.translate": ("idMso", "Translate"),
    "word.menus.spelling-error.separator-4": ("reason", "separator"),
    "word.menus.spelling-error.link": ("idMso", "InsertLinkGallery"),
    "word.menus.spelling-error.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.tracked-change.type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate": ("reason", "search-box"),
    "word.menus.tracked-change.cut": ("idMso", "Cut"),
    "word.menus.tracked-change.copy": ("idMso", "Copy"),
    "word.menus.tracked-change.paste-options": ("idMso", "PasteMenu"),
    "word.menus.tracked-change.separator": ("reason", "separator"),
    "word.menus.tracked-change.copy-link-to-location": ("reason", "context-only-command"),
    "word.menus.tracked-change.separator-2": ("reason", "separator"),
    "word.menus.tracked-change.accept-insertion": ("reason", "context-only-command"),
    "word.menus.tracked-change.reject-insertion": ("reason", "context-only-command"),
    "word.menus.tracked-change.track-changes": ("idMso", "ReviewTrackChangesMenu"),
    "word.menus.tracked-change.separator-3": ("reason", "separator"),
    "word.menus.tracked-change.link": ("idMso", "InsertLinkGallery"),
    "word.menus.tracked-change.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.tracked-change.mini-toolbar.edit-with-copilot": ("reason", "copilot-action"),
    "word.menus.tracked-change.mini-toolbar.font": ("idMso", "Font"),
    "word.menus.tracked-change.mini-toolbar.font-size": ("idMso", "FontSize"),
    "word.menus.tracked-change.mini-toolbar.grow-font": ("idMso", "FontSizeIncreaseWord"),
    "word.menus.tracked-change.mini-toolbar.shrink-font": ("idMso", "FontSizeDecreaseWord"),
    "word.menus.tracked-change.mini-toolbar.format-painter": ("idMso", "FormatPainter"),
    "word.menus.tracked-change.mini-toolbar.bold": ("idMso", "Bold"),
    "word.menus.tracked-change.mini-toolbar.italic": ("idMso", "Italic"),
    "word.menus.tracked-change.mini-toolbar.underline": ("idMso", "Underline"),
    "word.menus.tracked-change.mini-toolbar.text-highlight-color": ("idMso", "TextHighlightColorPicker"),
    "word.menus.tracked-change.mini-toolbar.font-color": ("idMso", "FontColorPicker"),
    "word.menus.tracked-change.mini-toolbar.bullets": ("idMso", "BulletsGalleryWord"),
    "word.menus.tracked-change.mini-toolbar.numbering": ("idMso", "NumberingGalleryWord"),
    "word.menus.tracked-change.mini-toolbar.styles": ("idMso", "QuickStylesGallery"),
    "word.menus.tracked-change.mini-toolbar.new-comment": ("idMso", "ReviewNewComment"),
    "word.menus.comment.link-to-comment": ("reason", "comment-card-action"),
    "word.menus.comment.resolve-thread": ("reason", "comment-card-action"),
    "word.menus.comment.delete-thread": ("reason", "comment-card-action"),
    "word.menus.text-selected.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.text-selected.synonyms.separator": ("reason", "separator"),
    "word.menus.text-selected.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.text-caret.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.text-caret.synonyms.separator": ("reason", "separator"),
    "word.menus.text-caret.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.table.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.table.synonyms.separator": ("reason", "separator"),
    "word.menus.table.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.header.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.header.synonyms.separator": ("reason", "separator"),
    "word.menus.header.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.footer.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.footer.synonyms.separator": ("reason", "separator"),
    "word.menus.footer.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.hyperlink.synonyms.synonym-suggestions": ("reason", "context-only-command"),
    "word.menus.hyperlink.synonyms.separator": ("reason", "separator"),
    "word.menus.hyperlink.synonyms.thesaurus": ("idMso", "Thesaurus"),
    "word.menus.spelling-error.spelling.spelling-suggestion": ("reason", "context-only-command"),
    "word.menus.spelling-error.spelling.spelling-suggestion.read-aloud": ("idMso", "ReadAloud"),
    "word.menus.spelling-error.spelling.spelling-suggestion.change-all": ("reason", "context-only-command"),
    "word.menus.spelling-error.spelling.spelling-suggestion.add-to-autocorrect": ("reason", "context-only-command"),
    "word.menus.spelling-error.spelling.spelling-suggestion.autocorrect-options": ("idMso", "AutoCorrect"),
    "word.menus.spelling-error.spelling.separator": ("reason", "separator"),
    "word.menus.spelling-error.spelling.add-to-dictionary": ("reason", "context-only-command"),
    "word.menus.spelling-error.spelling.ignore-all": ("reason", "context-only-command"),
    "word.menus.spelling-error.spelling.see-more": ("reason", "context-only-command"),
    "word.menus.text-selected.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.text-caret.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.table.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.header.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.footer.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.hyperlink.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.spelling-error.copy-as-markdown": ("reason", "context-only-command"),
    "word.menus.tracked-change.copy-as-markdown": ("reason", "context-only-command"),
}


TOOL_TYPES = {"Button": "button", "ComboBox": "comboBox", "SplitButton": "splitButton", "MenuItem": "menu"}
IDLE_SECONDS = 0.8  # Word is left alone this long after a selection, before its menu is asked for
TICKED, UNTICKED = 1, 0  # UI Automation's toggle states that count as read


class Invalid(Exception):
    """What was read, or a file, is not a whole and lawful menus inventory."""


def clean(text) -> str:
    return " ".join(str(text or "").split())


def by_slug(name):
    return next(c for c in CONTEXTS if c["slug"] == name)


def menu_id(spec) -> str:
    return f"{ROOT}.{spec['slug']}"


def toolbar_id(spec) -> str:
    return f"{menu_id(spec)}.mini-toolbar"


def named(node) -> str:
    """A node's name, fetched now when it carries a `read` in place of one. Called only where the rules allow."""
    if "name" not in node and callable(node.get("read")):
        node["name"] = clean(node["read"]())
    return clean(node.get("name"))


def _band(above, group):
    """Where the line between two groups of items is drawn: the strip between the end of the group above and the
    first item of this one. Word leaves it inside the group, above its first item (a menu), or between the two
    groups (a gallery submenu such as Wrap Text): either way it ends where the first item begins. A node that
    holds that place alone, or None when the two groups were not measured so."""
    kids = group.get("children") or []
    box, first, over = group.get("rect"), kids[0].get("rect") if kids else None, above.get("rect")
    if not box or not first or not over or not (over[3] <= box[1] <= first[1] and over[3] < first[1]):
        return None
    return {"rect": (box[0], over[3], box[2], first[1])}


def menu_items(nodes: list, spec, what="menu") -> list:
    """The items of a menu, from the children of its container (plain nodes: `role`, `class_name`, `enabled`,
    `expandable`, a lazy `read` for the name, `children` for a group). A group of items ends in a separator when
    another follows. An item's own children are never looked at: the inner button of a split button, the entries
    of a gallery and the choices of a submenu are not this function's to read."""
    items, above = [], None

    def one(node):
        role = node.get("role")
        if role == "Edit":  # the menu's own search box
            return {"label": named(node), "type": "editBox", "node": node}
        if role == "SplitButton":
            return {"label": named(node), "type": "splitButton", "node": node}
        if role == "Menu" and node.get("class_name") == GALLERY_CLASS:
            return {"label": named(node), "type": "gallery", "node": node}
        if role == "ListItem":  # a choice of a gallery submenu the list names as fixed (Wrap Text)
            return {"label": named(node), "type": "galleryItem", "node": node}
        if role == "MenuItem":
            item = {"label": named(node), "type": "menu" if node.get("expandable") else "button", "node": node}
            if "toggle" in node:  # an item that carries a tick (Track Changes, Edit Points)
                if node["toggle"] not in (TICKED, UNTICKED):
                    raise Invalid(f"whether {item['label']} of the {spec['title']} {what} is ticked could not be "
                                  f"read; it is not recorded as unticked")
                item["checked"] = node["toggle"] == TICKED
            return item
        raise Invalid(f"the {spec['title']} {what} holds a {role} ({node.get('class_name')}), which the rules of "
                      f"scripts/lib/word_menus.py do not know; it is not passed over")
    for node in nodes:
        if node.get("role") == "Group":
            if above is not None and items and items[-1]["type"] != "separator":
                items.append({"label": SEPARATOR, "type": "separator", "node": _band(above, node)})
            above = node
            items += [one(k) for k in node.get("children", [])]
        else:
            items.append(one(node))
    for item in items:
        if not item["label"]:
            raise Invalid(f"an item of the {spec['title']} {what} has no name")
        if item["type"] == "separator" or item["label"] in FOLLOWS:
            continue
        item["enabled"] = bool(item["node"].get("enabled", True))
    return items


def proofing_items(nodes: list, spec, label: str) -> tuple[list, dict | None]:
    """Read a proofing submenu (`Spelling` or `Synonyms`) according to `WORDS[label]` without ever reading a word's
    name. Verifies the exact group layout before fetching any name, records the dynamic word group as one synthetic
    placeholder (`Spelling Suggestion` splitButton or `Synonym Suggestions` gallery), reads fixed commands only from
    verified command groups, and returns `(items, sample_node)` where `sample_node` is the representative word split
    button to expand for `Spelling` (or None when `WORDS[label]['suggestion_submenu']` is None)."""
    if label not in WORDS:
        raise Invalid(f"{label} of the {spec['title']} context menu is not in WORDS of scripts/lib/word_menus.py")
    rule = WORDS[label]
    expected_groups = 1 + len(rule["command_groups"])
    if len(nodes) != expected_groups or any(n.get("role") != "Group" for n in nodes):
        raise Invalid(f"the {spec['title']} {label} submenu must have {expected_groups} groups as WORDS specifies, "
                      f"not {[n.get('role') for n in nodes]}")
    word_group = nodes[rule["word_group"]]
    word_kids = word_group.get("children") or []
    if not word_kids:
        raise Invalid(f"the {spec['title']} {label} submenu word group is empty")
    want_role, want_exp = rule["word_role"], rule["word_expandable"]
    all_words = all(
        k.get("role") == want_role
        and bool(k.get("expandable")) == want_exp
        and bool(k.get("enabled", True))
        for k in word_kids
    )
    empty_shape = rule["empty_placeholder"]
    if all_words:
        placeholder_node = word_kids[0] if rule["word_type"] == "splitButton" else word_group
        placeholder = {"label": rule["word_label"], "type": rule["word_type"], "node": placeholder_node,
                       "enabled": True}
        sample = word_kids[0] if rule["suggestion_submenu"] is not None else None
    elif (empty_shape is not None and len(word_kids) == 1
          and (word_kids[0].get("role"), bool(word_kids[0].get("expandable")),
               bool(word_kids[0].get("enabled", True))) == empty_shape):
        placeholder = {"label": rule["word_label"], "type": rule["word_type"], "node": word_group, "enabled": False}
        sample = None
    else:
        found = [(k.get("role"), bool(k.get("expandable")), bool(k.get("enabled", True))) for k in word_kids]
        raise Invalid(f"the {spec['title']} {label} submenu word group does not match WORDS ({found})")
    items = [placeholder]
    above = word_group
    for idx, want_count in rule["command_groups"]:
        cmd_group = nodes[idx]
        cmd_kids = cmd_group.get("children") or []
        if len(cmd_kids) != want_count:
            raise Invalid(f"the {spec['title']} {label} submenu command group {idx} must hold {want_count} plain "
                          f"MenuItem(s) as WORDS specifies, not {len(cmd_kids)}")
        if any(k.get("role") != "MenuItem" or bool(k.get("expandable")) or "toggle" in k for k in cmd_kids):
            found = [(k.get("role"), bool(k.get("expandable")), "toggle" in k) for k in cmd_kids]
            raise Invalid(f"the {spec['title']} {label} submenu command group {idx} must hold plain MenuItems alone, "
                          f"not {found}")
        items.append({"label": SEPARATOR, "type": "separator", "node": _band(above, cmd_group)})
        above = cmd_group
        items += menu_items([cmd_group], spec, f"{label} submenu")
    return items, sample


def suggestion_items(nodes: list, spec, label: str) -> list | None:
    """Validate a representative proofing suggestion's dropdown without reading any name first. Returns its command
    items when `nodes` matches `WORDS[label]['suggestion_submenu']` exactly (single group of four plain non-expandable
    non-toggle MenuItems), or None (0 name reads) when the arrangement is unexpected so the caller records it closed."""
    sub_rule = WORDS.get(label, {}).get("suggestion_submenu")
    if sub_rule is None:
        return None
    if len(nodes) != sub_rule["groups"] or any(n.get("role") != "Group" for n in nodes):
        return None
    kids = nodes[0].get("children") or []
    if len(kids) != sub_rule["count"]:
        return None
    if any(k.get("role") != sub_rule["item_role"] or bool(k.get("expandable")) != sub_rule["expandable"]
           or "toggle" in k for k in kids):
        return None
    return menu_items(nodes, spec, f"{label} suggestion submenu")


def toolbar_items(nodes: list, spec) -> list:
    """The controls of a mini toolbar, from the children of its bar. A combo box and a drop-down standing straight
    in the bar have no name of their own, or one that carries what is chosen in them: they take the labels
    `unnamed` gives by position and nothing of theirs is read. A button that is a toggle carries its raw state."""
    items, labels = [], list(spec.get("unnamed", ()))
    for node in nodes:
        role = node.get("role")
        if role not in TOOL_TYPES:
            raise Invalid(f"the {spec['title']} mini toolbar holds a {role} ({node.get('class_name')}), which the "
                          f"rules of scripts/lib/word_menus.py do not know; it is not passed over")
        if role in ("ComboBox", "MenuItem"):
            if not labels:
                raise Invalid(f"the {spec['title']} mini toolbar shows more unnamed controls than "
                              f"scripts/lib/word_menus.py names for it")
            item = {"label": labels.pop(0), "type": TOOL_TYPES[role], "node": node}
        else:
            item = {"label": named(node), "type": TOOL_TYPES[role], "node": node}
            if "toggle" in node:  # a button that is on or off, and a split button that shows it is (Bullets)
                if node["toggle"] not in (TICKED, UNTICKED):
                    raise Invalid(f"whether {item['label']} of the {spec['title']} mini toolbar is on could not "
                                  f"be read; it is not recorded as off")
                item["checked"] = node["toggle"] == TICKED
                if role == "Button":
                    item["type"] = "toggleButton"
        if not item["label"]:
            raise Invalid(f"a control of the {spec['title']} mini toolbar has no name")
        item["enabled"] = bool(node.get("enabled", True))
        items.append(item)
    if labels:
        raise Invalid(f"the {spec['title']} mini toolbar shows fewer unnamed controls than "
                      f"scripts/lib/word_menus.py names for it ({', '.join(labels)} not seen)")
    return items


def signature(items: list) -> tuple:
    """What two readings of a menu or a toolbar must agree on."""
    return tuple((i["label"], i["type"], i.get("enabled"), i.get("checked"),
                  signature(i["choices"]) if "choices" in i else None) for i in items)


def records(spec, order: int, menu_node, items: list, bar_node, tools, base) -> list:
    """The records of one context: its `contextMenu`, the menu's items in order (a fixed submenu's choices under
    their item), and the `miniToolbar` with its controls when the context shows one. `base(rid, kind, label,
    order, node, parent, **extra)` makes a record; `node` is None for a separator."""
    rid = menu_id(spec)
    menu = base(rid, "contextMenu", spec["title"], order, menu_node, None, condition=spec["condition"])
    out, used = [menu], {rid}

    def fresh(parent, label):
        rid_, n = f"{parent}.{slug(label)}", 2
        while rid_ in used:
            rid_, n = f"{parent}.{slug(label)}-{n}", n + 1
        used.add(rid_)
        return rid_

    def state(item):
        extra = {}
        if item.get("enabled") is False:
            extra["enabled"] = False
        if "checked" in item:
            extra["checked"] = item["checked"]
        return extra

    def place(parent, entries):
        made = []
        for at, item in enumerate(entries):
            item_id = fresh(parent, item["label"])
            extra = state(item)
            idmso = command_for(item_id)
            if idmso is not None:
                extra["idMso"] = idmso
            rec = base(item_id, "menuItem", item["label"], at, item["node"], parent,
                       controlType=item["type"], **extra)
            made.append(rec)
            if "choices" in item:
                below = place(rec["id"], item["choices"])
                rec["itemCount"] = len(item["choices"])
                made += below
        return made
    out += place(rid, items)
    if tools is not None:
        bar = base(toolbar_id(spec), "miniToolbar", TOOLBAR, len(items), bar_node, rid, itemCount=len(tools))
        used.add(bar["id"])
        out.append(bar)
        for at, item in enumerate(tools):
            ctrl_id = fresh(bar["id"], item["label"])
            extra = state(item)
            idmso = command_for(ctrl_id)
            if idmso is not None:
                extra["idMso"] = idmso
            out.append(base(ctrl_id, "control", item["label"], at, item["node"], bar["id"],
                            controlType=item["type"], **extra))
    menu["itemCount"] = len(out) - 1
    return out


def missing(spec, under: list, *, allow_closed_nested: frozenset | set = frozenset()) -> list:
    """What `REQUIRED` says the context must show that the records under its menu do not: an item, a control of
    the toolbar or a choice of a fixed submenu (each counted), or the state the list gives it. Entries in
    `allow_closed_nested` (pairs `(outer_label, inner_label)`) permit a proofing suggestion to stay recorded closed
    when the live capture deliberately declined to read an unexpected dropdown layout."""
    wanted = REQUIRED.get(spec["slug"])
    if wanted is None:
        return ["an entry in REQUIRED of scripts/lib/word_menus.py: nothing says what it must show"]
    rid, bar, lacking = menu_id(spec), toolbar_id(spec), []
    items = [r for r in under if r.get("kind") == "menuItem" and r.get("parent") == rid]
    tools = [r for r in under if r.get("kind") == "control" and r.get("parent") == bar]

    def hold(found, need, where):
        """Each entry of `need` against the records of its label and type, in order: how many there are, and the
        state the entry gives (the nth entry of a label holds the nth record of it)."""
        by_key = {}
        for rec in found:
            by_key.setdefault((rec.get("label"), rec.get("controlType")), []).append(rec)
        seen = Counter()
        for entry in need:
            key, flags = (entry[0], entry[1]), frozenset(entry[2:])
            at, seen[key] = seen[key], seen[key] + 1
            if at >= len(by_key.get(key, ())):
                total = sum(1 for e in need if (e[0], e[1]) == key)
                if at == len(by_key.get(key, ())):  # said once for a label, however many are short
                    lacking.append(f"{key[0]} ({key[1]}){f' {total} times' if total > 1 else ''} {where}")
                continue
            rec = by_key[key][at]
            if key[0] in FOLLOWS:
                if "enabled" in rec:
                    lacking.append(f"{key[0]} without a state {where}: whether it is available follows the "
                                   f"clipboard")
            elif ("disabled" in flags) != (rec.get("enabled") is False):
                lacking.append(f"{key[0]} {'disabled' if 'disabled' in flags else 'available'} {where}")
            ticked = True if "checked" in flags else False if "unchecked" in flags else None
            if rec.get("checked") is not ticked:
                lacking.append(f"{key[0]} {where} " + ("without `checked`: it carries no tick" if ticked is None
                                                         else f"{'ticked' if ticked else 'not ticked'} (`checked`)"))
    hold(items, wanted.get("menu", ()), "in its menu")
    hold(tools, wanted.get("toolbar", ()), "on its mini toolbar")
    fixed = wanted.get("submenus", {})
    nested_req = wanted.get("nested_submenus", {})
    for label in spec["submenus"]:
        if label not in fixed:
            lacking.append(f"an entry for the {label} submenu in REQUIRED of scripts/lib/word_menus.py")
            continue
        owners = [r for r in items if r.get("label") == label]
        below_owner = [r for r in under if owners and r.get("parent") == owners[0]["id"]]
        hold(below_owner, fixed[label], f"under {label}")
        if label in WORDS and WORDS[label].get("suggestion_submenu") is not None:
            inner_label = WORDS[label]["word_label"]
            key = (label, inner_label)
            if key not in nested_req:
                lacking.append(f"an entry for {label} > {inner_label} in REQUIRED of scripts/lib/word_menus.py")
            else:
                inners = [r for r in below_owner if r.get("label") == inner_label]
                deep = [r for r in under if inners and r.get("parent") == inners[0]["id"]]
                if not deep and key in allow_closed_nested:
                    continue
                hold(deep, nested_req[key], f"under {label} > {inner_label}")
    return lacking


def command_for(rid: str) -> str | None:
    """The declared Word idMso for `rid` from `COMMANDS`, or None when `rid` has a no-command reason or no entry."""
    entry = COMMANDS.get(rid)
    if isinstance(entry, tuple) and len(entry) == 2 and entry[0] == "idMso" and isinstance(entry[1], str):
        return entry[1]
    return None


@functools.lru_cache(maxsize=8)
def _load_command_targets_cached(
    root: Path, cmd_sig: tuple[int, int], rib_sig: tuple[int, int]
) -> tuple[frozenset[str], dict[str, tuple[str, ...]], dict[str, frozenset[str]]]:
    del cmd_sig, rib_sig
    known: set[str] = set()
    ribbon_children: dict[str, list[str]] = {}
    ribbon_no_idmso: dict[str, set[str]] = {}
    for name in ("commands.json", "ribbon.json"):
        target = root / name
        try:
            raw = target.read_bytes()
        except OSError as exc:
            raise Invalid(f"required sibling inventory file {target} could not be read: {exc}") from None
        data = json.loads(raw.decode("utf-8"))
        if name == "commands.json":
            for rec in data:
                im = rec.get("idMso")
                if isinstance(im, str) and im:
                    known.add(im)
        else:
            by_parent: dict[str, list[dict]] = {}
            for rec in data:
                parent = rec.get("parent")
                if isinstance(parent, str):
                    by_parent.setdefault(parent, []).append(rec)
            for rec in data:
                im = rec.get("idMso")
                if isinstance(im, str) and im:
                    known.add(im)
                    kids = ribbon_children.setdefault(im, [])
                    no_im = ribbon_no_idmso.setdefault(im, set())
                    for child in by_parent.get(rec.get("id", ""), ()):
                        label = child.get("label")
                        if isinstance(label, str):
                            if label not in kids:
                                kids.append(label)
                            if not child.get("idMso"):
                                no_im.add(label)
    return (
        frozenset(known),
        {im: tuple(labels) for im, labels in ribbon_children.items()},
        {im: frozenset(labels) for im, labels in ribbon_no_idmso.items()},
    )


def load_command_targets(
    inventory_dir: Path | None = None,
) -> tuple[frozenset[str], dict[str, tuple[str, ...]], dict[str, frozenset[str]]]:
    """Load all valid idMso targets from word/commands.json and word/ribbon.json, the fixed child labels
    recorded under each word/ribbon.json idMso, and the subset of those child labels that carry no idMso."""
    root = Path(inventory_dir).resolve() if inventory_dir is not None else WORD_INVENTORY.resolve()
    sigs: list[tuple[int, int]] = []
    for name in ("commands.json", "ribbon.json"):
        target = root / name
        try:
            st = target.stat()
        except OSError as exc:
            raise Invalid(f"required sibling inventory file {target} is missing or unreadable: {exc}") from None
        if not stat.S_ISREG(st.st_mode):
            raise Invalid(f"required sibling inventory file {target} is missing or not a regular file")
        sigs.append((st.st_mtime_ns, st.st_size))
    return _load_command_targets_cached(root, sigs[0], sigs[1])


def _is_ribbon_submenu_child(rec: dict, by_id: dict, ribbon_no_idmso: dict[str, frozenset[str]]) -> bool:
    if rec.get("kind") != "menuItem":
        return False
    parent = by_id.get(rec.get("parent"))
    if not isinstance(parent, dict) or parent.get("kind") != "menuItem":
        return False
    p_entry = COMMANDS.get(parent.get("id", ""))
    if not (isinstance(p_entry, tuple) and len(p_entry) == 2 and p_entry[0] == "idMso"):
        return False
    parent_im = p_entry[1]
    return parent_im in ribbon_no_idmso and rec.get("label") in ribbon_no_idmso[parent_im]


def _reason_eligible(reason: str, rec: dict, by_id: dict, ribbon_no_idmso: dict[str, frozenset[str]]) -> bool:
    kind, ctype, label = rec.get("kind"), rec.get("controlType"), rec.get("label")
    if reason == "separator":
        return kind == "menuItem" and ctype == "separator" and label == SEPARATOR
    if reason == "search-box":
        return kind == "menuItem" and ctype == "editBox" and label == SEARCH[0]
    if reason == "comment-card-action":
        return kind == "menuItem" and rec.get("parent") == f"{ROOT}.comment"
    if reason == "copilot-action":
        return kind == "control" and label == "Edit with Copilot"
    if reason == "ribbon-submenu-choice":
        return _is_ribbon_submenu_child(rec, by_id, ribbon_no_idmso)
    if reason == "context-only-command":
        return (label in CONTEXT_ONLY_LABELS
                and ctype not in ("separator", "editBox")
                and rec.get("parent") != f"{ROOT}.comment"
                and label != "Edit with Copilot"
                and not _is_ribbon_submenu_child(rec, by_id, ribbon_no_idmso))
    return False


def _validate_commands_table(known_idmsos: frozenset[str], problems: list[str]) -> None:
    for rid, entry in COMMANDS.items():
        if not isinstance(entry, tuple) or len(entry) != 2 or entry[0] not in ("idMso", "reason"):
            problems.append(f"COMMANDS[{rid!r}]: entry must be ('idMso', value) or ('reason', value)")
            continue
        mode, val = entry
        if mode == "idMso":
            if not isinstance(val, str) or val not in known_idmsos:
                problems.append(f"COMMANDS[{rid!r}]: idMso {val!r} is not in word/commands.json or word/ribbon.json")
        else:
            if val not in NO_COMMAND_REASONS:
                problems.append(f"COMMANDS[{rid!r}]: reason {val!r} is not in NO_COMMAND_REASONS")


def validate(records_: list, known_idmsos: frozenset[str] | None = None,
             ribbon_children: dict[str, tuple[str, ...]] | None = None,
             ribbon_no_idmso: dict[str, frozenset[str]] | None = None,
             inventory_dir: Path | None = None) -> None:
    """Refuse a menus inventory that is not whole: every context of `CONTEXTS` there under its title and its
    selection, with everything `REQUIRED` says it must show and the states it gives; a mini toolbar where the list
    says one shows and none where it says none; every count held; no submenu recorded open but those the list
    names as fixed; every menuItem and control carrying its declared `idMso` from `COMMANDS` (and closed
    ribbon-linked controls resolving to `word/ribbon.json` with their promised fixed choices) or an eligible reason
    from `NO_COMMAND_REASONS`. Raises Invalid naming every problem."""
    if known_idmsos is None or ribbon_children is None or ribbon_no_idmso is None:
        if ribbon_children is not None and ribbon_no_idmso is None and known_idmsos is not None:
            ribbon_no_idmso = {im: frozenset(labels) for im, labels in ribbon_children.items()}
        else:
            loaded_idmsos, loaded_ribbon, loaded_no_im = load_command_targets(inventory_dir)
            if known_idmsos is None:
                known_idmsos = loaded_idmsos
            if ribbon_children is None:
                ribbon_children = loaded_ribbon
            if ribbon_no_idmso is None:
                ribbon_no_idmso = loaded_no_im
    problems, by_id, children = [], {}, {}
    _validate_commands_table(known_idmsos, problems)
    for rec in records_:
        if not isinstance(rec, dict) or not isinstance(rec.get("id"), str) or not rec["id"]:
            raise Invalid("a menus record has no id")
        if rec["id"] in by_id:
            problems.append(f"duplicate record id {rec['id']}")
        by_id[rec["id"]] = rec
    lawful = {"menuItem": ("contextMenu", "menuItem"), "miniToolbar": ("contextMenu",), "control": ("miniToolbar",)}
    for rec in records_:
        rid, kind, parent = rec["id"], rec.get("kind"), rec.get("parent")
        if rec.get("app") != "word":
            problems.append(f"{rid}: app must be 'word'")
        if not rid.startswith(ROOT + "."):
            problems.append(f"{rid}: a menus record's id starts with {ROOT}.")
        if ADDRESS.search(str(rec.get("label", ""))):
            problems.append(f"{rid}: an e-mail address is the owner's data, never a label")
        if kind == "contextMenu":
            if "parent" in rec:
                problems.append(f"{rid}: a context menu has no parent")
        elif kind not in lawful:
            problems.append(f"{rid}: a {kind} is not a menu, an item, a mini toolbar or a control of one")
        elif parent not in by_id:
            problems.append(f"{rid}: its parent {parent} is not in the file")
        elif by_id[parent].get("kind") not in lawful[kind]:
            problems.append(f"{rid}: a {kind} does not stand under a {by_id[parent].get('kind')}")
        else:
            children.setdefault(parent, []).append(rec)
        if not isinstance(rec.get("bounds"), dict):
            problems.append(f"{rid}: no bounds, so where it stands is not recorded (a capture outside the capture "
                            f"profile, or a place that could not be measured, is not published)")
        if "condition" in rec and kind != "contextMenu":
            problems.append(f"{rid}: `condition` belongs to the context menu")
        if "checked" in rec and not (
                (kind == "control" and rec.get("controlType") in ("toggleButton", "splitButton"))
                or (kind == "menuItem" and rec.get("controlType") == "button")):
            problems.append(f"{rid}: `checked` belongs to an item that carries a tick, or to a toggle or a split "
                            f"button of a mini toolbar")
        if rec.get("controlType") == "toggleButton" and not isinstance(rec.get("checked"), bool):
            problems.append(f"{rid}: a toggle is recorded with whether it is on (`checked`)")

    for rec in records_:
        rid, kind = rec["id"], rec.get("kind")
        if kind not in ("menuItem", "control"):
            if "idMso" in rec:
                problems.append(f"{rid}: `idMso` belongs to a menuItem or control, not a {kind}")
            continue
        entry = COMMANDS.get(rid)
        if entry is None:
            problems.append(f"{rid}: no entry in COMMANDS of scripts/lib/word_menus.py")
            continue
        if not isinstance(entry, tuple) or len(entry) != 2 or entry[0] not in ("idMso", "reason"):
            continue
        mode, expected = entry
        actual = rec.get("idMso")
        if mode == "idMso":
            if actual is None:
                problems.append(f"{rid}: missing idMso {expected!r} declared in COMMANDS of scripts/lib/word_menus.py")
            elif actual != expected:
                problems.append(f"{rid}: idMso is {actual!r}, not {expected!r} declared in COMMANDS")
            elif rec.get("controlType") in CLOSED_RIBBON_TYPES and not children.get(rid):
                if expected not in ribbon_children:
                    problems.append(f"{rid}: closed control {expected!r} has no target record in word/ribbon.json")
                elif expected not in CLOSED_RIBBON_FIXED_CHOICES:
                    problems.append(f"{rid}: closed control {expected!r} has no promised fixed choices in "
                                    f"CLOSED_RIBBON_FIXED_CHOICES")
                else:
                    missing_choices = sorted(CLOSED_RIBBON_FIXED_CHOICES[expected] - set(ribbon_children[expected]))
                    if missing_choices:
                        label_kind = ("fixed static choices (excluding dynamic entries)"
                                      if expected in DYNAMIC_CLOSED_CONTROLS else "fixed choices")
                        problems.append(f"{rid}: closed control {expected!r} is missing promised {label_kind} "
                                        f"under its word/ribbon.json target: {', '.join(missing_choices)}")
        else:
            if actual is not None:
                problems.append(f"{rid}: carries idMso {actual!r} despite no-command reason {expected!r}")
            if expected in NO_COMMAND_REASONS and not _reason_eligible(expected, rec, by_id, ribbon_no_idmso):
                problems.append(f"{rid}: no-command reason {expected!r} is not eligible for this {kind} "
                                f"({rec.get('controlType')}, {rec.get('label')!r})")

    def held(rec, count):
        if not isinstance(rec.get("itemCount"), int) or isinstance(rec.get("itemCount"), bool):
            problems.append(f"{rec['id']}: no itemCount, so a lost record goes unseen")
        elif rec["itemCount"] != count:
            problems.append(f"{rec['id']}: holds {count} of the {rec['itemCount']} records the capture recorded")
    known = {menu_id(spec) for spec in CONTEXTS}
    for rec in records_:
        if rec.get("kind") == "contextMenu" and rec["id"] not in known:
            problems.append(f"{rec['id']}: not one of the contexts scripts/lib/word_menus.py lists")
    for spec in CONTEXTS:
        rid = menu_id(spec)
        menu = by_id.get(rid)
        if menu is None or menu.get("kind") != "contextMenu":
            problems.append(f"the {spec['title']} context menu ({rid}) is not recorded")
            continue
        if menu.get("label") != spec["title"]:
            problems.append(f"{rid}: is called {menu.get('label')!r}, not {spec['title']}")
        if menu.get("condition") != spec["condition"]:
            problems.append(f"{rid}: its condition is {menu.get('condition')!r}, not the selection the list gives "
                            f"it ({spec['condition']})")
        under = below(children, rid)
        held(menu, len(under))
        bars = [r for r in under if r.get("kind") == "miniToolbar"]
        if spec["toolbar"] and len(bars) != 1:
            problems.append(f"{rid}: the {spec['title']} context shows a mini toolbar, and {len(bars)} are recorded")
        if not spec["toolbar"] and bars:
            problems.append(f"{rid}: the {spec['title']} context shows no mini toolbar, and one is recorded")
        for bar in bars:
            held(bar, len(below(children, bar["id"])))
        for rec in under:
            if rec.get("kind") == "menuItem" and children.get(rec["id"]):
                held(rec, len(children[rec["id"]]))
                parent_rec = by_id.get(rec.get("parent"))
                top_allowed = rec.get("parent") == rid and rec.get("label") in spec["submenus"]
                nested_allowed = (
                    isinstance(parent_rec, dict)
                    and parent_rec.get("parent") == rid
                    and parent_rec.get("label") in spec["submenus"]
                    and parent_rec.get("label") in WORDS
                    and WORDS[parent_rec["label"]].get("suggestion_submenu") is not None
                    and rec.get("label") == WORDS[parent_rec["label"]]["word_label"]
                    and rec.get("controlType") == WORDS[parent_rec["label"]]["word_type"]
                )
                if not (top_allowed or nested_allowed):
                    problems.append(f"{rec['id']}: a submenu is recorded open only where the list names it as "
                                    f"fixed, one level deep (or under a proofing suggestion splitButton in WORDS)")
        for lack in missing(spec, under):
            problems.append(f"{rid}: the {spec['title']} context must show {lack}")
    if problems:
        raise Invalid("; ".join(problems))
