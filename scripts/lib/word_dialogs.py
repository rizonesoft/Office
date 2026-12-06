# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""The rules of Word's dialog inventory, `design/inventory/word/dialogs.json` (D02 T01 §34).

Pure functions, shared by the capture (`scripts/capture-ui.py --dialogs`), the checker
(`scripts/check-inventory.py`) and the tests.

    word.dialogs.<dialog>                dialog     `openedBy` (the ribbon record whose command opens it) and
                                                    `itemCount` (every tab, heading and control under it)
    word.dialogs.<dialog>.<tab>          dialogTab  a tab, in order; `itemCount` is every heading and control under it
    word.dialogs.<...>.<heading>         group      a heading; its controls are its children
    word.dialogs.<...>.<control>         setting    a control, with `controlType`; `enabled` false when disabled;
                                                    `condition` `expanded` when it shows only in the expanded dialog
    word.dialogs.<...>.<choice>          menuItem   a fixed choice of a list or a menu

A dialog is opened by its own command over the capture's blank document and closed with its Cancel button, or its
Close button where it has no Cancel; no other button is pressed but one the list names as expanding the dialog.
Nothing typed or chosen is read, and no entry of a list of the document's or this PC's data. A control that every
tab of a dialog shows (its OK and Cancel) is recorded once, under the dialog.

Word has two kinds of dialog. A newer one (Track Changes Options) is built like Word Options, and a list of fixed
choices in it is opened, read and closed again with nothing chosen. An old one (`old` below; Font, Paragraph and
most others) offers UI Automation no way to open a list except to press it, and pressing is a toggle that Word
does not keep in step: on 2026-11-13 a list of the Paragraph dialog closed by itself, the second press opened it
again, and the capture's blank document came out changed. So the lists of an old dialog, and the buttons of Find
and Replace that open a menu, are recorded without their choices, by rule, and their choices are D02 T01 §40's.

What a capture reports about itself proves nothing, so `DIALOGS` is written by hand from the live dialogs of the
reference build, and the capture and the checker both hold a file against it.
"""
from word_backstage import ADDRESS, CONTROL_TYPES, below, slug

ROOT = "word.dialogs"
EXPANDED = "expanded"
# Controls whose own name carries what is chosen in them (a colour button names its colour): the caption before
# the control, and the label the control is recorded under. Such a control's name is never read.
VALUED = {"font color": "Font Color", "underline color": "Underline Color"}
# Each dialog: its id's last part, the title Word shows on it, the idMso of the command that opens it
# (design/inventory/word/baseline.json lists every one), the record of design/inventory/word/ribbon.json that
# command belongs to, and its tabs in order. What each tab must show is in REQUIRED, below.
#   `old` says the dialog is one of Word's old ones, whose lists stay closed (see above).
#   `expand` names the button that expands the dialog and the one that puts it back.
#   `environment` names the lists of a newer dialog whose choices are this PC's or the document's data.
#   `unnamed` gives labels, by role and in order, to controls Word gives no name.
#   `recipients` says the dialog needs a mail merge data source, for which the capture attaches its own fixture.
#   `valued` names the captions whose control names what is chosen in it; such a control's name is never read.
# Find and Replace is not modal and is taken after the modal dialogs; the one that needs a data source comes last.
DIALOGS = (
    {"slug": "font", "old": True, "title": "Font", "valued": VALUED,
     "command": "FontDialog", "openedBy": "word.home.font.font-fontdialog",
     "tabs": ("Font", "Advanced")},
    {"slug": "paragraph", "old": True, "title": "Paragraph", "command": "ParagraphDialog",
     "openedBy": "word.home.paragraph.paragraph", "tabs": ("Indents and Spacing", "Line and Page Breaks")},
    {"slug": "page-setup", "old": True, "title": "Page Setup", "command": "PageSetupDialog",
     "openedBy": "word.layout.page-setup.page-setup", "tabs": ("Margins", "Paper", "Layout")},
    {"slug": "footnote-and-endnote", "old": True, "title": "Footnote and Endnote", "command": "FootnoteEndnoteDialog",
     "openedBy": "word.references.footnotes.footnote-and-endnote-dialog", "tabs": (),
     "unnamed": {"ComboBox": ("Footnotes location", "Endnotes location")}},
    {"slug": "track-changes-options", "title": "Track Changes Options", "command": "ReviewChangeTrackingOptions",
     "openedBy": "word.review.markup.change-tracking-options", "tabs": ()},
    {"slug": "insert-table", "old": True, "title": "Insert Table", "command": "TableInsertDialogWord",
     "openedBy": "word.insert.tables.table.insert-table", "tabs": ()},
    {"slug": "symbol", "old": True, "title": "Symbol", "command": "SymbolsDialog",
     "openedBy": "word.insert.symbols.symbol.more-symbols", "tabs": ("Symbols", "Special Characters")},
    # Index and Table of Contents are one dialog of four tabs, of which each command enables its own alone: the
    # tab a command enables is that dialog's, and the tabs it shows disabled are the other commands'.
    {"slug": "index", "old": True, "title": "Index",
     "command": "IndexInsert", "openedBy": "word.references.index.insert-index",
     "tabs": ("Index",)},
    {"slug": "table-of-contents", "old": True, "title": "Table of Contents", "command": "TableOfContentsDialog",
     "openedBy": "word.references.table-of-contents.table-of-contents.custom-table-of-contents",
     "tabs": ("Table of Contents",)},
    {"slug": "bookmark", "old": True, "title": "Bookmark",
     "command": "BookmarkInsert", "openedBy": "word.insert.links.bookmark",
     "tabs": ()},
    {"slug": "find-and-replace", "old": True, "title": "Find and Replace", "command": "ReplaceDialog",
     "openedBy": "word.home.editing.replace", "tabs": ("Find", "Replace", "Go To"),
     "expand": ("More >>", "<< Less")},
    {"slug": "mail-merge-recipients", "old": True, "title": "Mail Merge Recipients",
     "command": "MailMergeRecipientsEditList",
     "openedBy": "word.mailings.start-mail-merge.edit-recipient-list", "tabs": (),
     "unnamed": {"List": ("Recipients",)},
     "recipients": True},
)
COMMANDS = frozenset(d["command"] for d in DIALOGS)

# Closed set of reasons a `setting` button in `design/inventory/word/options.json` is never pressed by the
# capture (D02 T01 §41), each documented in `design/inventory/REFERENCE.md`.
OPTIONS_REASONS = frozenset({
    "acts-at-once",
    "folder-picker",
    "web-page",
    "windows-settings",
    "installs-component",
    "requires-selection",
    "requires-missing-fonts",
    "web-dialog",
})

# Word Options `setting` buttons that open a safe, cancelable child dialog (D02 T01 §41).
# Each entry names its exact `openedBy` button id in `design/inventory/word/options.json`, the Word Options
# category, optional group heading, button label, expected child window title, and tabs or inner categories.
# `closes_parent` marks a button (Add-ins -> Go...) whose invocation closes Word Options itself; it runs last.
OPTIONS_DIALOGS = (
    {"slug": "autocorrect", "old": True, "title": "AutoCorrect: English (United States)",
     "openedBy": "word.options.proofing.autocorrect-options.autocorrect-options",
     "category": "Proofing", "group": "AutoCorrect options", "button": "AutoCorrect Options...",
     "tabs": ("AutoCorrect", "Math AutoCorrect", "AutoFormat As You Type", "AutoFormat", "Actions"),
     "relabel": {"Fractions (1/2) with fraction character (\u00bd)": "Fractions (1/2) with fraction character (1/2)"}},
    {"slug": "custom-dictionaries", "title": "Custom Dictionaries",
     "openedBy": "word.options.proofing.when-correcting-spelling-in-microsoft-office-programs.custom-dictionaries",
     "category": "Proofing", "group": "When correcting spelling in Microsoft Office programs",
     "button": "Custom Dictionaries...", "tabs": (),
     "environment": ("Dictionary language",)},
    {"slug": "grammar-settings", "old": True, "title": "Grammar Settings",
     "openedBy": "word.options.proofing.when-correcting-spelling-and-grammar-in-word.settings",
     "category": "Proofing", "group": "When correcting spelling and grammar in Word",
     "button": "Settings...", "tabs": ()},
    {"slug": "cut-copy-paste-settings", "old": True, "title": "Settings",
     "openedBy": "word.options.advanced.cut-copy-and-paste.settings",
     "category": "Advanced", "group": "Cut, copy, and paste", "button": "Settings...", "tabs": ()},
    {"slug": "file-locations", "old": True, "title": "File Locations",
     "openedBy": "word.options.advanced.general.file-locations",
     "category": "Advanced", "group": "General", "button": "File Locations...",
     "tabs": ("File Locations",)},
    {"slug": "web-options", "old": True, "title": "Web Options",
     "openedBy": "word.options.advanced.general.web-options",
     "category": "Advanced", "group": "General", "button": "Web Options...",
     "tabs": ("Browsers", "Files", "Pictures", "Encoding", "Fonts")},
    {"slug": "customize-keyboard", "old": True, "title": "Customize Keyboard",
     "openedBy": "word.options.customize-ribbon.customize",
     "category": "Customize Ribbon", "group": None, "button": "Customize...", "tabs": ()},
    {"slug": "rename", "title": "Rename",
     "openedBy": "word.options.customize-ribbon.rename",
     "category": "Customize Ribbon", "group": None, "button": "Rename...", "tabs": ()},
    {"slug": "trust-center", "title": "Trust Center",
     "openedBy": "word.options.trust-center.microsoft-word-trust-center.trust-center-settings",
     "category": "Trust Center", "group": "Microsoft Word Trust Center",
     "button": "Trust Center Settings...", "tabs": (),
     "relabel": {
         "For each file type, you can select the Open and Save check boxes. By selecting Open, Word blocks this file type, or opens it in Protected View. By selecting Save, Word prevents saving in this file type.": "File Types",
     },
     "categories": (
         "Trusted Publishers", "Trusted Locations", "Trusted Documents", "Trusted Add-in Catalogs",
         "Add-ins", "ActiveX Settings", "Macro Settings", "Protected View", "Message Bar",
         "File Block Settings", "Privacy Options", "Form-based Sign-in", "Protocol Settings",
     )},
    {"slug": "com-add-ins", "old": True, "title": "COM Add-ins",
     "openedBy": "word.options.add-ins.go",
     "category": "Add-ins", "group": None, "button": "Go...", "tabs": (),
     "paired_captions": ("Location", "Load Behavior"),
     "closes_parent": True},
)

# Every remaining `setting` button in `design/inventory/word/options.json` and why the capture never presses it.
OPTIONS_ABSENT = {
    "word.options.general.privacy-settings.privacy-settings": "web-dialog",
    "word.options.proofing.when-correcting-spelling-and-grammar-in-word.check-document": "acts-at-once",
    "word.options.save.save-documents.browse": "folder-picker",
    "word.options.save.save-documents.browse-2": "folder-picker",
    "word.options.save.offline-editing-options-for-document-management-server-files.learn-more": "web-page",
    "word.options.save.cache-settings.delete-cached-files": "acts-at-once",
    "word.options.language.office-display-language.add-a-language": "installs-component",
    "word.options.language.office-display-language.move-up": "acts-at-once",
    "word.options.language.office-display-language.move-down": "acts-at-once",
    "word.options.language.office-display-language.set-as-preferred": "acts-at-once",
    "word.options.language.office-authoring-languages-and-proofing.add-a-language": "installs-component",
    "word.options.language.office-authoring-languages-and-proofing.remove": "acts-at-once",
    "word.options.language.office-authoring-languages-and-proofing.set-as-preferred": "acts-at-once",
    "word.options.language.office-authoring-languages-and-proofing.install-additional-keyboards-from-windows-settings": "windows-settings",
    "word.options.advanced.show-document-content.font-substitution": "requires-missing-fonts",
    "word.options.customize-ribbon.add": "acts-at-once",
    "word.options.customize-ribbon.remove": "acts-at-once",
    "word.options.customize-ribbon.new-tab": "acts-at-once",
    "word.options.customize-ribbon.new-group": "acts-at-once",
    "word.options.customize-ribbon.move-up": "acts-at-once",
    "word.options.customize-ribbon.move-down": "acts-at-once",
    "word.options.quick-access-toolbar.add": "acts-at-once",
    "word.options.quick-access-toolbar.remove": "acts-at-once",
    "word.options.quick-access-toolbar.modify": "requires-selection",
    "word.options.quick-access-toolbar.move-up": "acts-at-once",
    "word.options.quick-access-toolbar.move-down": "acts-at-once",
    "word.options.trust-center.security-more.microsoft-trust-center": "web-page",
}

ALL_DIALOGS = DIALOGS + OPTIONS_DIALOGS
# What each dialog must show, by tab ("" for the dialog's own controls, which no tab holds): label, control
# type and, for a control of the expanded dialog, EXPANDED. Read from the live dialogs of the reference build
# on 2026-11-13 and reviewed record by record; a control this does not name is recorded and allowed.
REQUIRED = {
    "font": {
        "Font": (("Font", "editBox"), ("Font", "listBox"), ("Font style", "editBox"), ("Font style", "listBox"),
            ("Size", "editBox"), ("Size", "listBox"), ("Font Color", "button"), ("Underline style", "dropdown"),
            ("Underline Color", "button"), ("Effects", "label"), ("Strikethrough", "checkBox"),
            ("Double strikethrough", "checkBox"), ("Superscript", "checkBox"), ("Subscript", "checkBox"),
            ("Small caps", "checkBox"), ("All caps", "checkBox"), ("Hidden", "checkBox"), ("Preview", "label"),),
        "Advanced": (("Character Spacing", "label"), ("Scale", "editBox"), ("Spacing", "dropdown"),
            ("By", "spinner"), ("Position", "dropdown"), ("By", "spinner"), ("Kerning for fonts", "checkBox"),
            ("Points and above", "spinner"), ("OpenType Features", "label"), ("Ligatures", "dropdown"),
            ("Number spacing", "dropdown"), ("Number forms", "dropdown"), ("Stylistic sets", "dropdown"),
            ("Use Contextual Alternates", "checkBox"), ("Preview", "label"),),
        "": (("Set As Default", "button"), ("Text Effects...", "button"), ("OK", "button"), ("Cancel", "button"),),
    },
    "paragraph": {
        "Indents and Spacing": (("General", "label"), ("Alignment", "dropdown"), ("Outline level", "dropdown"),
            ("Collapsed by default", "checkBox"), ("Indentation", "label"), ("Left", "spinner"),
            ("Right", "spinner"), ("Special", "dropdown"), ("By", "spinner"), ("Mirror indents", "checkBox"),
            ("Spacing", "label"), ("Before", "spinner"), ("After", "spinner"), ("Line spacing", "dropdown"),
            ("At", "spinner"), ("Don't add space between paragraphs of the same style", "checkBox"),
            ("Preview", "label"),),
        "Line and Page Breaks": (("Pagination", "label"), ("Widow/Orphan control", "checkBox"),
            ("Keep with next", "checkBox"), ("Keep lines together", "checkBox"), ("Page break before", "checkBox"),
            ("Formatting exceptions", "label"), ("Suppress line numbers", "checkBox"),
            ("Don't hyphenate", "checkBox"), ("Textbox options", "label"), ("Tight wrap", "dropdown"),
            ("Preview", "label"),),
        "": (("Tabs...", "button"), ("Set As Default", "button"), ("OK", "button"), ("Cancel", "button"),),
    },
    "page-setup": {
        "Margins": (("Margins", "label"), ("Top", "spinner"), ("Bottom", "spinner"), ("Left", "spinner"),
            ("Right", "spinner"), ("Gutter", "spinner"), ("Gutter position", "dropdown"),
            ("Portrait", "radioButton"), ("Landscape", "radioButton"), ("Orientation", "label"),
            ("Multiple pages", "dropdown"), ("Apply to", "dropdown"), ("Preview", "label"),),
        "Paper": (("Paper size", "dropdown"), ("Width", "spinner"), ("Height", "spinner"), ("Paper source", "label"),
            ("First page", "listBox"), ("Other pages", "listBox"), ("Apply to", "dropdown"), ("Preview", "label"),
            ("Print Options...", "button"),),
        "Layout": (("Section", "label"), ("Section start", "dropdown"), ("Suppress endnotes", "checkBox"),
            ("Headers and footers", "label"), ("Different odd and even", "checkBox"),
            ("Different first page", "checkBox"), ("From edge", "label"), ("Header", "spinner"),
            ("Footer", "spinner"), ("Page", "label"), ("Vertical alignment", "dropdown"), ("Apply to", "dropdown"),
            ("Preview", "label"), ("Line Numbers...", "button"), ("Borders...", "button"),),
        "": (("Set As Default", "button"), ("OK", "button"), ("Cancel", "button"),),
    },
    "footnote-and-endnote": {
        "": (("Custom mark", "editBox"), ("Location", "label"), ("Footnotes", "radioButton"),
            ("Endnotes", "radioButton"), ("Footnotes location", "dropdown"), ("Endnotes location", "dropdown"),
            ("Convert...", "button"), ("Footnote layout", "label"), ("Columns", "dropdown"), ("Format", "label"),
            ("Number format", "dropdown"), ("Custom mark", "label"), ("Symbol...", "button"),
            ("Start at", "spinner"), ("Numbering", "dropdown"), ("Apply changes to", "dropdown"),
            ("Apply changes", "label"), ("Insert", "button"), ("Cancel", "button"), ("Apply", "button"),),
    },
    "track-changes-options": {
        "": (("Ink", "checkBox"), ("Insertions and Deletions", "checkBox"), ("Formatting", "checkBox"),
            ("Highlight Updates", "checkBox"), ("Other Authors", "checkBox"),
            ("Balloons in All Markup view show", "dropdown"), ("Reviewing Pane", "dropdown"),
            ("Advanced Options...", "button"), ("Change User Name...", "button"), ("OK", "button"),
            ("Cancel", "button"),),
    },
    "insert-table": {
        "": (("Table size", "label"), ("Number of columns", "spinner"), ("Number of rows", "spinner"),
            ("Fixed column width", "radioButton"), ("AutoFit to contents", "radioButton"),
            ("AutoFit to window", "radioButton"), ("AutoFit behavior", "spinner"),
            ("Remember dimensions for new tables", "checkBox"), ("OK", "button"), ("Cancel", "button"),),
    },
    "symbol": {
        "Symbols": (("Font", "editBox"), ("Subset", "dropdown"), ("Recently used symbols", "label"),
            ("Unicode name", "label"), ("Character code", "editBox"), ("from", "dropdown"),
            ("Shortcut key", "label"),),
        "Special Characters": (("Character", "label"), ("Character", "listBox"),),
        "": (("AutoCorrect...", "button"), ("Shortcut Key...", "button"), ("Insert", "button"), ("Cancel", "button"),),
    },
    "index": {
        "Index": (("Print Preview", "label"), ("Type", "label"), ("Indented", "radioButton"),
            ("Run-in", "radioButton"), ("Columns", "spinner"), ("Language", "dropdown"),
            ("Right align page numbers", "checkBox"), ("Tab leader", "dropdown"), ("Formats", "dropdown"),
            ("Mark Entry...", "button"), ("AutoMark...", "button"), ("Modify...", "button"), ("OK", "button"),
            ("Cancel", "button"),),
    },
    "table-of-contents": {
        "Table of Contents": (("General", "label"), ("Print Preview", "label"), ("Show page numbers", "checkBox"),
            ("Right align page numbers", "checkBox"), ("Tab leader", "dropdown"), ("Web Preview", "label"),
            ("Use hyperlinks instead of page numbers", "checkBox"), ("Formats", "dropdown"),
            ("Show levels", "spinner"), ("Options...", "button"), ("Modify...", "button"), ("OK", "button"),
            ("Cancel", "button"),),
    },
    "bookmark": {
        "": (("Bookmark name", "editBox"), ("Bookmark name", "listBox"), ("Add", "button"), ("Delete", "button"),
            ("Go To", "button"), ("Sort by", "label"), ("Name", "radioButton"), ("Location", "radioButton"),
            ("Hidden bookmarks", "checkBox"), ("Cancel", "button"),),
    },
    "find-and-replace": {
        "Find": (("Find In", "menu"), ("Reading Highlight", "menu"), ("Find what", "editBox"), ("More >>", "button"),
            ("Find Next", "button"), ("Cancel", "button"), ("Special", "menu", EXPANDED),
            ("Format", "menu", EXPANDED), ("Search", "dropdown", EXPANDED), ("Match case", "checkBox", EXPANDED),
            ("Find whole words only", "checkBox", EXPANDED), ("Use wildcards", "checkBox", EXPANDED),
            ("Sounds like (English)", "checkBox", EXPANDED), ("Find all word forms (English)", "checkBox", EXPANDED),
            ("Match prefix", "checkBox", EXPANDED), ("Match suffix", "checkBox", EXPANDED),
            ("Ignore punctuation characters", "checkBox", EXPANDED),
            ("Ignore white-space characters", "checkBox", EXPANDED), ("No Formatting", "button", EXPANDED),
            ("Find", "label", EXPANDED), ("Search Options", "label", EXPANDED),),
        "Replace": (("Find what", "editBox"), ("Replace with", "editBox"), ("More >>", "button"),
            ("Replace", "button"), ("Replace All", "button"), ("Find Next", "button"), ("Cancel", "button"),
            ("Special", "menu", EXPANDED), ("Format", "menu", EXPANDED), ("Search", "dropdown", EXPANDED),
            ("Match case", "checkBox", EXPANDED), ("Find whole words only", "checkBox", EXPANDED),
            ("Use wildcards", "checkBox", EXPANDED), ("Sounds like (English)", "checkBox", EXPANDED),
            ("Find all word forms (English)", "checkBox", EXPANDED), ("Match prefix", "checkBox", EXPANDED),
            ("Match suffix", "checkBox", EXPANDED), ("Ignore punctuation characters", "checkBox", EXPANDED),
            ("Ignore white-space characters", "checkBox", EXPANDED), ("No Formatting", "button", EXPANDED),
            ("Replace", "label", EXPANDED), ("Search Options", "label", EXPANDED),),
        "Go To": (("Go to what", "listBox"), ("Enter page number", "editBox"), ("Next", "button"),
            ("Previous", "button"), ("Close", "button"),),
    },
    "mail-merge-recipients": {
        "": (("Recipients", "listBox"), ("Data Source", "listBox"), ("Edit...", "button"), ("Refresh", "button"),
            ("Refine recipient list", "label"), ("Sort...", "button"), ("Filter...", "button"),
            ("Find duplicates...", "button"), ("Find recipient...", "button"), ("Validate addresses...", "button"),
            ("OK", "button"),),
    },
    "autocorrect": {
        "AutoCorrect": (("Show AutoCorrect Options buttons", "checkBox"), ("Correct TWo INitial CApitals", "checkBox"),
            ("Capitalize first letter of sentences", "checkBox"), ("Capitalize first letter of table cells", "checkBox"),
            ("Capitalize names of days", "checkBox"), ("Correct accidental usage of cAPS LOCK key", "checkBox"),
            ("Replace text as you type", "checkBox"), ("Plain text", "radioButton"), ("Formatted text", "radioButton"),
            ("Replace", "editBox"), ("Replace", "listBox"), ("With", "editBox"), ("Exceptions...", "button"),
            ("Add", "button"), ("Delete", "button"),
            ("Automatically use suggestions from the spelling checker", "checkBox"),),
        "Math AutoCorrect": (("Use Math AutoCorrect rules outside of math regions", "checkBox"),
            ("Replace text as you type", "checkBox"), ("Replace", "editBox"), ("Replace", "listBox"),
            ("With", "editBox"), ("Add", "button"), ("Delete", "button"), ("Recognized Functions...", "button"),),
        "AutoFormat As You Type": (("Replace as you type", "label"),
            ('"Straight quotes" with \u201csmart quotes\u201d', "checkBox"),
            ("Ordinals (1st) with superscript", "checkBox"),
            ("Fractions (1/2) with fraction character (1/2)", "checkBox"),
            ("Hyphens (--) with dash (-)", "checkBox"),
            ("Markdown for Heading, Bold, Italic and Strikethrough", "checkBox"),
            ("*Bold* and _italic_ with real formatting", "checkBox"),
            ("Internet and network paths with hyperlinks", "checkBox"),
            ("Nonbreakable space after one-letter preposition (Czech text only)", "checkBox"),
            ("Apply as you type", "label"), ("Automatic bulleted lists", "checkBox"),
            ("Automatic numbered lists", "checkBox"), ("Border lines", "checkBox"), ("Tables", "checkBox"),
            ("Built-in Heading styles", "checkBox"), ("Automatically as you type", "label"),
            ("Format beginning of list item like the one before it", "checkBox"),
            ("Set left- and first-indent with tabs and backspaces", "checkBox"),
            ("Define styles based on your formatting", "checkBox"),),
        "AutoFormat": (("Apply", "label"), ("Built-in Heading styles", "checkBox"), ("List styles", "checkBox"),
            ("Automatic bulleted lists", "checkBox"), ("Other paragraph styles", "checkBox"), ("Replace", "label"),
            ('"Straight quotes" with \u201csmart quotes\u201d', "checkBox"),
            ("Ordinals (1st) with superscript", "checkBox"),
            ("Fractions (1/2) with fraction character (1/2)", "checkBox"),
            ("Hyphens (--) with dash (-)", "checkBox"),
            ("*Bold* and _italic_ with real formatting", "checkBox"),
            ("Internet and network paths with hyperlinks", "checkBox"),
            ("Non-breakable space after one-letter prepositions (Czech text only)", "checkBox"),
            ("Preserve", "label"), ("Styles", "checkBox"), ("Always AutoFormat", "label"),
            ("Plain text e-mail documents", "checkBox"),),
        "Actions": (("Enable additional actions in the right-click menu", "checkBox"),
            ("Available actions", "listBox"),),
        "": (("OK", "button"), ("Cancel", "button"),),
    },
    "custom-dictionaries": {
        "": (("Dictionaries", "label"), ("Dictionaries", "listBox"), ("Edit Word List...", "button"),
            ("Change Default", "button"), ("New...", "button"), ("Add...", "button"), ("Remove", "button"),
            ("File path", "editBox"), ("Browse...", "button"), ("Dictionary language", "dropdown"),
            ("OK", "button"), ("Cancel", "button"),),
    },
    "grammar-settings": {
        "": (("Options", "listBox"), ("Writing style", "dropdown"), ("Options", "label"), ("Reset All", "button"),
            ("OK", "button"), ("Cancel", "button"),),
    },
    "cut-copy-paste-settings": {
        "": (("Default settings", "label"), ("Use default options for", "dropdown"), ("Individual options", "label"),
            ("Adjust sentence and word spacing automatically", "checkBox"),
            ("Adjust paragraph spacing on paste", "checkBox"),
            ("Adjust table formatting and alignment on paste", "checkBox"),
            ("Smart style behavior", "checkBox"),
            ("Merge formatting when pasting from Microsoft PowerPoint", "checkBox"),
            ("Adjust formatting when pasting from Microsoft Excel", "checkBox"),
            ("Merge pasted lists with surrounding lists", "checkBox"),
            ("OK", "button"), ("Cancel", "button"),),
    },
    "file-locations": {
        "File Locations": (("Location", "label"), ("File types", "listBox"), ("Modify...", "button"),
            ("OK", "button"), ("Close", "button"),),
    },
    "web-options": {
        "Browsers": (("Target Browsers", "label"), ("People who view this Web page will be using", "dropdown"),
            ("Each choice above gives smaller Web pages than the choice before", "label"), ("Options", "listBox"),),
        "Files": (("File names and locations", "label"), ("Organize supporting files in a folder", "checkBox"),
            ("Use long file names whenever possible", "checkBox"), ("Update links on save", "checkBox"),
            ("Default editor", "label"),
            ("Check if Office is the default editor for Web pages created in Office", "checkBox"),
            ("Check if Word is the default editor for all other Web pages", "checkBox"),),
        "Pictures": (("Target monitor", "label"), ("Screen size", "dropdown"), ("Pixels per inch", "editBox"),),
        "Encoding": (("Encoding", "label"), ("Reload the current document as", "dropdown"),
            ("Save this document as", "dropdown"), ("Always save Web pages in the default encoding", "checkBox"),),
        "Fonts": (("Default Fonts", "label"), ("Character set", "listBox"), ("Proportional font", "editBox"),
            ("Size", "editBox"), ("Fixed-width font", "editBox"), ("Size", "editBox"),),
        "": (("OK", "button"), ("Cancel", "button"),),
    },
    "customize-keyboard": {
        "": (("Specify a command", "label"), ("Categories", "listBox"), ("Commands", "listBox"),
            ("Specify keyboard sequence", "label"), ("Current keys", "listBox"),
            ("Press new shortcut key", "editBox"), ("Save changes in", "dropdown"), ("Description", "label"),
            ("Assign", "button"), ("Remove", "button"), ("Reset All...", "button"), ("Close", "button"),),
    },
    "rename": {
        "": (("Display name", "editBox"), ("OK", "button"), ("Cancel", "button"),),
    },
    "trust-center": {
        "Trusted Publishers": (("Trusted Publishers", "label"), ("Trusted Publishers", "listBox"),
            ("View", "button"), ("Remove", "button"),),
        "Trusted Locations": (("Trusted Locations", "label"), ("Path", "label"), ("Description", "label"),
            ("Date Modified", "label"), ("Sub Folders", "label"), ("Add new location...", "button"),
            ("Remove", "button"), ("Modify...", "button"),
            ("Allow Trusted Locations on my network (not recommended)", "checkBox"),
            ("Disable all Trusted Locations", "checkBox"),),
        "Trusted Documents": (("Allow documents on a network to be trusted", "checkBox"),
            ("Disable Trusted Documents", "checkBox"),
            ("Clear all Trusted Documents so that they are no longer trusted", "label"), ("Clear", "button"),),
        "Trusted Add-in Catalogs": (("Don't allow any web add-ins to start.", "checkBox"),
            ("Don't allow web add-ins from the Office Store to start.", "checkBox"),
            ("Next time Office starts, clear all previously-started web add-ins cache.", "checkBox"),
            ("Trusted Catalogs Table", "label"), ("Catalog Url", "editBox"), ("Add catalog", "button"),
            ("Catalog Url", "listBox"), ("Remove", "button"), ("Clear", "button"),),
        "Add-ins": (("Add-ins (COM, VSTO and Other)", "label"),
            ("Require Application Add-ins to be signed by Trusted Publisher", "checkBox"),
            ("Disable notification for unsigned add-ins (code will remain disabled)", "checkBox"),
            ("Disable all Application Add-ins (may impair functionality)", "checkBox"),),
        "ActiveX Settings": (("ActiveX Settings for all Office Applications", "radioButton"),
            ("Safe mode (helps limit the control\u2019s access to your computer)", "checkBox"),),
        "Macro Settings": (("Macro Settings", "radioButton"),
            ("Trust access to the VBA project object model", "checkBox"),),
        "Protected View": (("Protected View", "label"),
            ("Enable Protected View for files originating from the Internet", "checkBox"),
            ("Enable Protected View for files located in potentially unsafe locations", "checkBox"),
            ("Enable Protected View for Outlook attachments", "checkBox"),),
        "Message Bar": (("Showing the Message Bar", "radioButton"), ("Policy Tips", "label"),
            ("Show Policy Tip in the Message Bar. Turning this off will disable all Policy Tips unless your organization requires it.", "checkBox"),
            ("Enable Trust Center logging", "checkBox"),),
        "File Block Settings": (("File Block Settings", "label"), ("File Types", "listBox"),
            ("Open behavior for selected file types", "radioButton"), ("Restore Defaults", "button"),),
        "Privacy Options": (("Privacy Settings...", "button"), ("Read our privacy statement", "button"),
            ("View Diagnostic Data...", "button"),
            ("Warn before printing, saving or sending a file that contains tracked changes or comments", "checkBox"),
            ("Make hidden markup visible when opening or saving", "checkBox"),
            ("Remove personal information from file properties on save", "checkBox"),
            ("Document Inspector...", "button"), ("Research Options...", "button"),),
        "Form-based Sign-in": (("Sign-in Prompt Behavior", "radioButton"),
            ("Hosts allowed to show sign-in prompts", "label"),
            ("Hosts allowed to show sign-in prompts", "listBox"), ("Remove", "button"),),
        "Protocol Settings": (("When opening files", "label"), ("When opening files", "radioButton"),
            ("When opening files", "label"), ("When opening files", "radioButton"),),
        "": (("OK", "button"), ("Cancel", "button"),),
    },
    "com-add-ins": {
        "": (("OK", "button"), ("Cancel", "button"), ("Add...", "button"), ("Remove", "button"),
            ("Add-ins available", "listBox"), ("Location", "label"), ("Load Behavior", "label"),),
    },
}
TYPES = dict(CONTROL_TYPES, Document="editBox")
SKIPPED = frozenset({"ScrollBar", "Thumb", "Image", "TitleBar", "Separator", "Tab"})
SKIPPED_CLASSES = frozenset({"RichEdit20W"})  # the old dialogs' own hidden edit controls
CONTAINERS = frozenset({"Group", "Pane", "Custom", "ToolBar"})  # walked into; a named group is a record
CLOSERS = ("Cancel", "Close")  # the only buttons the capture closes a dialog with, in this order
COUNTED = ("dialogTab", "group", "setting")


class Invalid(Exception):
    """A dialog's tree or the dialogs inventory breaks one of the rules above."""


def clean(text) -> str:
    """A control's name as a label: without the colon the dialog lays it out with."""
    return str(text or "").strip().rstrip(":").strip()


def dialog_id(spec) -> str:
    return f"{ROOT}.{spec['slug']}"


def tab_id(spec, tab) -> str:
    return f"{dialog_id(spec)}.{slug(tab)}"


def by_slug(name):
    return next((d for d in ALL_DIALOGS if d["slug"] == name), None)


def pages_of(spec) -> tuple:
    """The tab or inner-category names a dialog spec expects in order."""
    return tuple(spec.get("categories") or spec.get("tabs") or ())


def family_specs(family: str) -> tuple:
    """The dialog specs belonging to a capture family: 'ribbon', 'options', or 'all'."""
    if family == "ribbon":
        return tuple(DIALOGS)
    if family == "options":
        return tuple(OPTIONS_DIALOGS)
    if family == "all":
        return tuple(DIALOGS) + tuple(OPTIONS_DIALOGS)
    raise Invalid(f"unknown dialog family {family!r}")


def merge_family(existing: list, fresh: list, family: str) -> list:
    """Refresh only `family` ('ribbon' or 'options') in `existing` with `fresh`, carrying hand-written fields on
    the refreshed family via `word_backstage.carry_behaviours`, dropping obsolete records from the refreshed
    family, and preserving the other family's records unchanged."""
    import word_backstage
    refreshed_prefixes = tuple(dialog_id(s) for s in family_specs(family))
    other_family = "options" if family == "ribbon" else "ribbon"
    other_prefixes = tuple(dialog_id(s) for s in family_specs(other_family))

    def in_prefixes(rid, prefixes):
        return any(rid == p or rid.startswith(p + ".") for p in prefixes)

    kept_other = [r for r in existing if isinstance(r, dict) and in_prefixes(str(r.get("id", "")), other_prefixes)]
    prior_refreshed = [r for r in existing if isinstance(r, dict)
                       and in_prefixes(str(r.get("id", "")), refreshed_prefixes)]
    carried = word_backstage.carry_behaviours(prior_refreshed, fresh)
    if family == "ribbon":
        return carried + kept_other
    return kept_other + carried


def ignore(node) -> bool:
    """Whether a node is a part of the dialog's own machinery and no control: the old dialogs' hidden edit
    controls, and an edit box with no name."""
    return node.get("class_name") in SKIPPED_CLASSES or (node.get("role") == "Edit" and "name" in node
                                                         and not node.get("name"))


def is_environment(spec):
    """A test, for one dialog, of whether a list is recorded without its choices: every list of an old dialog, and
    in a newer one a list whose choices are this PC's or the document's data."""
    names = frozenset(spec.get("environment", ()))
    return lambda _rid, label: bool(spec.get("old")) or label in names


def key_of(node):
    """What tells one control of a dialog from another across two readings: its role, its name where it has one,
    and where it stands."""
    return (node.get("role"), node.get("name"), tuple(node.get("rect") or ()))


def named(node):
    """A node's name, fetched now when it carries a `read` in place of one."""
    if "name" not in node and callable(node.get("read")):
        node["name"] = node["read"]()
    return node.get("name")


def own_buttons(nodes: list, valued=None) -> list:
    """The buttons of a reading that are the dialog's own to press or to share between tabs: every button but one
    that stands straight after a caption `valued` names. That one names what is chosen in it (a colour button),
    and its name is never asked. Without `valued` a dialog has no such button, and no text is read to look for
    one (the text before a button can be what a caption names)."""
    if not valued:
        return [n for n in nodes if n.get("role") == "Button"]
    return [n for before, n in zip([None] + list(nodes), nodes) if n.get("role") == "Button"
            and not (before is not None and before.get("role") == "Text"
                     and str(named(before) or "").casefold() in valued)]


def split_common(reads: list, valued=None) -> tuple:
    """For the readings of a dialog's tabs (each a list of plain nodes), the buttons every tab shows, taken from
    the first reading, and each reading without them: a dialog's own OK and Cancel stand under every tab. They are
    told by name (two tabs can show different buttons in one place), among `own_buttons` only."""
    if len(reads) < 2:
        return [], [list(nodes) for nodes in reads]
    shared = set.intersection(*({named(n) for n in own_buttons(nodes, valued)} for nodes in reads)) - {None, ""}

    def split(nodes):
        mine = [n for n in own_buttons(nodes, valued) if named(n) in shared]
        return mine, [n for n in nodes if not any(n is m for m in mine)]
    return split(reads[0])[0], [split(nodes)[1] for nodes in reads]


def added(collapsed: list, expanded: list, collapse_label: str) -> list:
    """The nodes the expanded dialog shows that the collapsed one did not, without the button that puts it back."""
    seen = {key_of(n) for n in collapsed}
    return [n for n in expanded if key_of(n) not in seen
            and not (n.get("role") == "Button" and n.get("name") == collapse_label)]


def rules_for(spec, label, used, order, expanded=False):
    """The rules `word_options.record_category` records one part of a dialog by."""
    return {"types": TYPES, "skipped": SKIPPED, "ignore": ignore, "is_environment": is_environment(spec),
            "containers": CONTAINERS, "groups": frozenset({"Group"}), "valued": spec.get("valued"),
            "relabel": spec.get("relabel"), "paired_captions": spec.get("paired_captions"),
            "unnamed": None if expanded else spec.get("unnamed"),
            "extra": {"condition": EXPANDED} if expanded else None, "used": used, "order": order,
            "noun": "dialog", "label": label,
            "said": {"environment": "list(s) recorded without choices (the lists of an old dialog are not opened)"}
            if spec.get("old") else None}


def missing(spec, records: list) -> list:
    """What `DIALOGS` / `OPTIONS_DIALOGS` says the dialog must show that `records` do not hold: a tab or inner
    category, or a control of a page (or of the dialog itself, under ""), by label, type and, for a control of the
    expanded dialog, its condition. Each is counted: a tab that must show two spinners labelled By holds two, and
    one does not stand for both."""
    from collections import Counter
    rid = dialog_id(spec)
    expected_pages = pages_of(spec)
    tabs = [r.get("label") for r in sorted((r for r in records if r.get("kind") == "dialogTab"
                                            and r.get("parent") == rid), key=lambda r: r.get("order", 0))]
    lacking = []
    if tabs != list(expected_pages):
        lacking.append("the tabs " + ", ".join(expected_pages) if expected_pages else "no tabs")
    tab_prefixes = tuple(tab_id(spec, t) + "." for t in expected_pages)
    for tab, wanted in REQUIRED.get(spec["slug"], {}).items():
        prefix = (tab_id(spec, tab) if tab else rid) + "."
        held = Counter((r.get("label"), r.get("controlType"), r.get("condition")) for r in records
                       if r.get("kind") == "setting" and str(r.get("id", "")).startswith(prefix)
                       # the dialog's own controls are those no tab holds
                       and (tab or not str(r.get("id", "")).startswith(tab_prefixes)))
        need = Counter((tuple(entry) + (None,))[:3] for entry in wanted)
        for (label, ctype, condition), count in need.items():
            if held[(label, ctype, condition)] < count:
                where = f"on {tab}" if tab else "of its own"
                times = f" {count} times" if count > 1 else ""
                lacking.append(f"{label} ({ctype}{', ' + condition if condition else ''}){times} {where}")
    return lacking


def validate_options_buttons(options_records: list) -> list:
    """Problems in the classification of Word Options `setting` buttons (`OPTIONS_DIALOGS` and `OPTIONS_ABSENT`)
    against `options_records` (`design/inventory/word/options.json`). `word.options.ok` and `word.options.cancel`
    are `control` records outside the 37 `setting` buttons."""
    problems = []
    buttons = {r["id"] for r in options_records
               if isinstance(r, dict) and r.get("kind") == "setting" and r.get("controlType") == "button"
               and isinstance(r.get("id"), str)}
    dialog_openers = [spec["openedBy"] for spec in OPTIONS_DIALOGS]
    if len(dialog_openers) != len(set(dialog_openers)):
        problems.append("OPTIONS_DIALOGS names the same options button twice")
    dialog_set = set(dialog_openers)
    absent_set = set(OPTIONS_ABSENT)
    overlap = sorted(dialog_set & absent_set)
    for bid in overlap:
        problems.append(f"{bid}: listed in both OPTIONS_DIALOGS and OPTIONS_ABSENT")
    for bid, reason in sorted(OPTIONS_ABSENT.items()):
        if reason not in OPTIONS_REASONS:
            problems.append(f"{bid}: undocumented options-button reason {reason!r}")
    for bid in sorted(buttons - dialog_set - absent_set):
        problems.append(f"{bid}: options button is in neither OPTIONS_DIALOGS nor OPTIONS_ABSENT")
    for bid in sorted((dialog_set | absent_set) - buttons):
        problems.append(f"{bid}: stale options button id (not a setting button in word/options.json)")
    return problems


def validate(records: list, ribbon_ids=None, options_records=None, scope: str = "all") -> None:
    """Refuse a dialogs inventory that is not whole: every dialog in `scope` ('all', 'ribbon', or 'options') there
    under its title, opened by the record the list names (a record of `ribbon.json` for §34 dialogs, or a `setting`
    button of `options.json` for §41 Options dialogs), with its tabs/categories in order and every control the list
    requires; every count the capture recorded held; a list with the choices it was read with, and a list of this
    PC's data with none. Raises Invalid naming every problem."""
    specs = family_specs(scope)
    problems, by_id, children = [], {}, {}
    options_button_ids = None
    if options_records is not None:
        problems += validate_options_buttons(options_records)
        options_button_ids = {r["id"] for r in options_records
                              if isinstance(r, dict) and r.get("kind") == "setting"
                              and r.get("controlType") == "button" and isinstance(r.get("id"), str)}
    for rec in records:
        if not isinstance(rec, dict) or not isinstance(rec.get("id"), str) or not rec["id"]:
            raise Invalid("a dialog record has no id")
        if rec["id"] in by_id:
            problems.append(f"duplicate record id {rec['id']}")
        by_id[rec["id"]] = rec
    for rec in records:
        rid, parent = rec["id"], rec.get("parent")
        if rec.get("app") != "word":
            problems.append(f"{rid}: app must be 'word'")
        if not rid.startswith(ROOT + "."):
            problems.append(f"{rid}: a dialog record's id starts with {ROOT}.")
        if rec.get("kind") == "dialog":
            if "parent" in rec:
                problems.append(f"{rid}: a dialog has no parent")
        elif parent not in by_id:
            problems.append(f"{rid}: its parent {parent} is not in the file")
        else:
            children.setdefault(parent, []).append(rec)
            if rec.get("kind") not in COUNTED + ("menuItem",):
                problems.append(f"{rid}: a {rec.get('kind')} is not a tab, a heading, a control or a choice")
        if ADDRESS.search(str(rec.get("label", ""))):
            problems.append(f"{rid}: an e-mail address is the owner's data, never a label")
        if "openedBy" in rec and rec.get("kind") != "dialog":
            problems.append(f"{rid}: `openedBy` belongs to the dialog")
        if "condition" in rec and rec["condition"] != EXPANDED:
            problems.append(f"{rid}: the only condition of a dialog's record is {EXPANDED}")

    def held(rec, count, many):
        if not isinstance(rec.get("itemCount"), int) or isinstance(rec.get("itemCount"), bool):
            problems.append(f"{rec['id']}: no itemCount, so a lost record goes unseen")
        elif rec["itemCount"] != count:
            problems.append(f"{rec['id']}: holds {count} of the {rec['itemCount']} {many} the capture recorded")

    known = {dialog_id(spec) for spec in specs}
    options_slugs = {spec["slug"] for spec in OPTIONS_DIALOGS}
    for rec in records:
        if rec.get("kind") == "dialog" and rec["id"] not in known:
            problems.append(f"{rec['id']}: not one of the dialogs scripts/lib/word_dialogs.py lists")
    for spec in specs:
        rid = dialog_id(spec)
        dialog = by_id.get(rid)
        if dialog is None or dialog.get("kind") != "dialog":
            problems.append(f"the {spec['title']} dialog ({rid}) is not recorded")
            continue
        if dialog.get("label") != spec["title"]:
            problems.append(f"{rid}: is titled {dialog.get('label')!r}, not {spec['title']}")
        if dialog.get("openedBy") != spec["openedBy"]:
            problems.append(f"{rid}: openedBy is {dialog.get('openedBy')!r}, not {spec['openedBy']}")
        elif spec["slug"] in options_slugs:
            if options_button_ids is not None and spec["openedBy"] not in options_button_ids:
                problems.append(f"{rid}: its opener {spec['openedBy']} is not a setting button of the options inventory")
        elif ribbon_ids is not None and spec["openedBy"] not in ribbon_ids:
            problems.append(f"{rid}: its opener {spec['openedBy']} is not a record of the ribbon inventory")
        under = below(children, rid)
        held(dialog, sum(1 for r in under if r.get("kind") in COUNTED), "tabs, headings and controls")
        for lack in missing(spec, under):
            problems.append(f"{rid}: the {spec['title']} dialog must show {lack}")
        environment = is_environment(spec)
        for rec in under:
            items = children.get(rec["id"], [])
            choices = [k for k in items if k.get("kind") == "menuItem"]
            if rec.get("kind") == "dialogTab":
                held(rec, sum(1 for r in below(children, rec["id"]) if r.get("kind") in ("group", "setting")),
                     "headings and controls")
            if rec.get("kind") != "setting":
                continue
            ctype = rec.get("controlType")
            if not ctype:
                problems.append(f"{rec['id']}: a control has a controlType")
            opened = ctype in ("dropdown", "menu") or (ctype == "radioButton" and choices)
            closed = ctype in ("dropdown", "menu") and (environment(rec["id"], rec.get("label"))
                                                        or rec.get("enabled") is False)
            if closed and (choices or "itemCount" in rec):
                problems.append(f"{rec['id']}: {rec.get('label')} is recorded without choices (this PC's or the "
                                f"document's data, or a list that was disabled)")
            elif opened and not closed:
                if not choices:
                    problems.append(f"{rec['id']}: {rec.get('label')} opens to choices, and none is recorded")
                elif rec.get("itemCount") != len(choices):
                    problems.append(f"{rec['id']}: holds {len(choices)} of the {rec.get('itemCount')} choices the "
                                    f"capture recorded")
            elif choices:
                problems.append(f"{rec['id']}: a {ctype} has no choices, and {len(choices)} are recorded under it")
    if problems:
        raise Invalid("; ".join(problems))
