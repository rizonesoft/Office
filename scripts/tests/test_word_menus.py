# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""scripts/lib/word_menus.py: the rules of Word's context menu inventory, and the checker's use of them
(D02 T01 §35)."""
import copy
import importlib.util
from pathlib import Path
import sys
import unittest
import unittest.mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "lib"))
import word_menus as wm  # noqa: E402  (scripts/lib is put on the path just above)

spec = importlib.util.spec_from_file_location("check_inventory_for_menus", SCRIPTS / "check-inventory.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

SOURCE = {"source": "uia:16.0.20527.20150", "capturedFrom": "16.0.20527.20150"}


def item(entry, choices=None, nested=None):
    """An item as word_menus.menu_items and toolbar_items make it, from an entry of REQUIRED."""
    label, ctype, flags = entry[0], entry[1], set(entry[2:])
    made = {"label": label, "type": ctype, "node": None}
    if label not in wm.FOLLOWS:
        made["enabled"] = "disabled" not in flags
    if flags & {"checked", "unchecked"}:
        made["checked"] = "checked" in flags
    if choices is not None:
        made["choices"] = [item(c, nested.get((label, c[0])) if nested else None) for c in choices]
    return made


def base(rid, kind, label, order, node, parent, **extra):
    record = {"id": rid, "app": "word", "kind": kind, "label": label, "order": order, **SOURCE, **extra,
              "bounds": {"x": 2, "y": 28 * order, "width": 220, "height": 28}, "captureProfile": "fhd-100"}
    if parent:
        record["parent"] = parent
    return record


def inventory(required=None):
    """A whole menus inventory, built by the module's own `records` from the hand-written lists: every context
    with the items, the states, the fixed and proofing submenus' choices and the mini toolbar the lists require."""
    required, out = required or wm.REQUIRED, []
    for order, spec_ in enumerate(wm.CONTEXTS):
        wanted = required[spec_["slug"]]
        nested = wanted.get("nested_submenus", {})
        items = [item(e, wanted.get("submenus", {}).get(e[0]) if e[0] in spec_["submenus"] else None, nested=nested)
                 for e in wanted["menu"]]
        tools = [item(e) for e in wanted["toolbar"]] if spec_["toolbar"] else None
        out += wm.records(spec_, order, None, items, None, tools, base)
    return out


def refusal(records):
    try:
        wm.validate(records)
    except wm.Invalid as exc:
        return str(exc)
    return ""


def without(records, rid):
    """The records without `rid` and what stands under it, the counts of what holds it lowered to match: a file
    whose own counts agree, so only the hand-written list can tell."""
    gone = {rid}
    for rec in records:  # records stand after their parent
        if rec.get("parent") in gone:
            gone.add(rec["id"])
    kept = copy.deepcopy([r for r in records if r["id"] not in gone])
    by_id = {r["id"]: r for r in records}
    parent = by_id[rid].get("parent")
    direct = True
    while parent:
        holder = next(r for r in kept if r["id"] == parent)
        if "itemCount" in holder:
            holder["itemCount"] -= len(gone) if holder["kind"] == "contextMenu" or not direct else 1
        direct, parent = False, by_id[parent].get("parent")
    return kept


class Rules(unittest.TestCase):
    def test_the_lists_agree_with_each_other(self):
        self.assertEqual(set(wm.REQUIRED), {c["slug"] for c in wm.CONTEXTS})
        self.assertEqual(len(wm.CONTEXTS), 11)
        for spec_ in wm.CONTEXTS:
            wanted = wm.REQUIRED[spec_["slug"]]
            self.assertTrue(wanted["menu"], spec_["slug"])
            self.assertEqual(spec_["toolbar"], bool(wanted.get("toolbar")), spec_["slug"])
            self.assertEqual(set(spec_["submenus"]), set(wanted.get("submenus", {})), spec_["slug"])
            labels = {e[0] for e in wanted["menu"]}
            self.assertLessEqual(set(spec_["submenus"]), labels, spec_["slug"])
            unnamed = [e[0] for e in wanted.get("toolbar", ()) if e[1] in ("comboBox", "menu")]
            self.assertEqual(unnamed, list(spec_["unnamed"]), spec_["slug"])
            for entry in list(wanted["menu"]) + list(wanted.get("toolbar", ())) + [
                    c for choices in wanted.get("submenus", {}).values() for c in choices]:
                self.assertLessEqual(set(entry[2:]), {"disabled", "checked", "unchecked"}, entry)
                self.assertFalse(entry[0] in wm.FOLLOWS and entry[2:], entry)
        # the two text states and the header and the footer are contexts of their own (plan review, gap 1)
        self.assertLessEqual({"text-selected", "text-caret", "header", "footer"}, set(wm.REQUIRED))

    def test_a_whole_inventory_passes_and_the_checker_agrees(self):
        records = inventory()
        self.assertEqual(refusal(records), "")
        self.assertEqual(ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", records), [])
        self.assertEqual(sum(1 for r in records if r["kind"] == "contextMenu"), 11)
        self.assertEqual(sum(1 for r in records if r["kind"] == "miniToolbar"), 9)
        by_id = {r["id"]: r for r in records}
        self.assertEqual(by_id["word.menus.text-caret"]["condition"],
                         "the caret stands in a word of body text, nothing selected")
        self.assertIs(by_id["word.menus.text-caret.cut"]["enabled"], False)
        self.assertNotIn("enabled", by_id["word.menus.text-selected.cut"])
        self.assertNotIn("enabled", by_id["word.menus.text-selected.paste-options"])
        self.assertIs(by_id["word.menus.tracked-change.track-changes"]["checked"], False)
        self.assertIs(by_id["word.menus.hyperlink.mini-toolbar.underline"]["checked"], True)
        insert = by_id["word.menus.table.insert"]
        self.assertEqual((insert["controlType"], insert["itemCount"]), ("menu", 5))
        self.assertEqual(by_id["word.menus.table.insert.insert-rows-above"]["parent"], insert["id"])
        self.assertEqual(by_id["word.menus.comment"]["itemCount"], 3)

    def test_a_missing_context_is_refused_by_name_though_its_twin_is_there(self):
        records = inventory()
        for slug, title in (("text-caret", "Text, a caret in a word"), ("text-selected", "Text, a word selected"),
                            ("footer", "Footer"), ("header", "Header")):
            said = refusal(without(records, f"word.menus.{slug}"))
            self.assertIn(f"the {title} context menu (word.menus.{slug}) is not recorded", said)
            self.assertEqual(said.count("is not recorded"), 1, said)
        said = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", without(records, "word.menus.footer"))
        self.assertEqual(len(said), 1)
        self.assertIn("the Footer context menu", said[0])

    def test_a_state_that_changed_is_refused_with_every_item_and_count_kept(self):
        records = inventory()

        def changed(rid, **fields):
            out = copy.deepcopy(records)
            rec = next(r for r in out if r["id"] == rid)
            for key, value in fields.items():
                if value is None:
                    rec.pop(key)
                else:
                    rec[key] = value
            self.assertEqual(len(out), len(records))
            return refusal(out)
        self.assertIn("must show Cut available in its menu", changed("word.menus.text-selected.cut", enabled=False))
        self.assertIn("must show Cut disabled in its menu", changed("word.menus.text-caret.cut", enabled=None))
        self.assertIn("Paste Options without a state in its menu",
                      changed("word.menus.text-caret.paste-options", enabled=False))
        self.assertIn("New Comment disabled on its mini toolbar",
                      changed("word.menus.header.mini-toolbar.new-comment", enabled=None))
        self.assertIn("a toggle is recorded with whether it is on",
                      changed("word.menus.text-selected.mini-toolbar.bold", checked=None))
        self.assertIn("Underline on its mini toolbar ticked",
                      changed("word.menus.hyperlink.mini-toolbar.underline", checked=False))
        self.assertIn("Track Changes in its menu not ticked",
                      changed("word.menus.tracked-change.track-changes", checked=True))
        self.assertIn("Cut in its menu without `checked`", changed("word.menus.text-selected.cut", checked=True))
        self.assertIn("Edit Wrap Points disabled under Wrap Text",
                      changed("word.menus.picture.wrap-text.edit-wrap-points", enabled=None))
        self.assertIn("its condition is 'a word is selected', not the selection the list gives it",
                      changed("word.menus.text-selected", condition="a word is selected"))
        self.assertIn("`condition` belongs to the context menu",
                      changed("word.menus.text-selected.cut", condition="a word of body text is selected"))

    def test_a_required_entry_is_counted(self):
        required = copy.deepcopy(wm.REQUIRED)
        required["comment"]["menu"] += (("Delete thread", "button"),)  # the list asks for two of them
        commands = dict(wm.COMMANDS)
        commands["word.menus.comment.delete-thread-2"] = ("reason", "comment-card-action")
        with unittest.mock.patch.dict(wm.REQUIRED, required), unittest.mock.patch.dict(wm.COMMANDS, commands):
            two = inventory()
            self.assertEqual(refusal(two), "")
            one = without(two, "word.menus.comment.delete-thread-2")
            self.assertIn("must show Delete thread (button) 2 times in its menu", refusal(one))

    def test_a_fixed_submenu_the_list_says_nothing_about_is_refused(self):
        records = inventory()
        required = copy.deepcopy(wm.REQUIRED)
        del required["table"]["submenus"]["Insert"]  # the list opens it and does not say what it must hold
        with unittest.mock.patch.dict(wm.REQUIRED, required):
            self.assertIn("word.menus.table: the Table cell context must show an entry for the Insert submenu in "
                          "REQUIRED of scripts/lib/word_menus.py", refusal(records))

    def test_what_a_context_must_show_is_held_whatever_the_counts_say(self):
        records = inventory()
        for rid, said in (
                ("word.menus.text-selected.synonyms", "must show Synonyms (menu) in its menu"),
                ("word.menus.shape.mini-toolbar.fill", "must show Fill (menu) on its mini toolbar"),
                ("word.menus.table.insert.insert-cells", "must show Insert Cells... (button) under Insert"),
                ("word.menus.shape.send-to-back.send-backward", "must show Send Backward (button) under Send to Back"),
                ("word.menus.picture.wrap-text.square", "must show Square (galleryItem) under Wrap Text")):
            self.assertIn(said, refusal(without(records, rid)), rid)
        # another type under the same label does not stand in for it
        out = copy.deepcopy(records)
        next(r for r in out if r["id"] == "word.menus.text-selected.synonyms")["controlType"] = "button"
        self.assertIn("must show Synonyms (menu) in its menu", refusal(out))

    def test_the_mini_toolbar_is_there_where_the_list_says_and_only_there(self):
        records = inventory()
        said = refusal(without(records, "word.menus.table.mini-toolbar"))
        self.assertIn("the Table cell context shows a mini toolbar, and 0 are recorded", said)
        out = copy.deepcopy(records)
        out.append(base("word.menus.spelling-error.mini-toolbar", "miniToolbar", wm.TOOLBAR, 99, None,
                        "word.menus.spelling-error", itemCount=0))
        next(r for r in out if r["id"] == "word.menus.spelling-error")["itemCount"] += 1
        self.assertIn("the Spelling error context shows no mini toolbar, and one is recorded", refusal(out))

    def test_a_submenu_is_open_only_where_the_list_names_it(self):
        out = copy.deepcopy(inventory())
        owner = next(r for r in out if r["id"] == "word.menus.text-caret.link")
        owner["itemCount"] = 1
        out.append(base("word.menus.text-caret.link.recent", "menuItem", "recent", 0, None, owner["id"],
                        controlType="button"))
        next(r for r in out if r["id"] == "word.menus.text-caret")["itemCount"] += 1
        self.assertIn("word.menus.text-caret.link: a submenu is recorded open only where the list names it",
                      refusal(out))

    def test_counts_identity_and_shape_are_held(self):
        records = inventory()
        out = copy.deepcopy(records)
        total = next(r for r in records if r["id"] == "word.menus.text-selected")["itemCount"]
        del out[5]
        self.assertIn(f"word.menus.text-selected: holds {total - 1} of the {total} records the capture recorded",
                      refusal(out))
        out = copy.deepcopy(records)
        next(r for r in out if r["id"] == "word.menus.table.insert").pop("itemCount")
        self.assertIn("word.menus.table.insert: no itemCount", refusal(out))
        out = copy.deepcopy(records) + [copy.deepcopy(records[1])]
        self.assertIn(f"duplicate record id {records[1]['id']}", refusal(out))
        out = copy.deepcopy(records)
        out.append(base("word.menus.footnote", "contextMenu", "Footnote", 11, None, None, itemCount=0))
        self.assertIn("word.menus.footnote: not one of the contexts", refusal(out))
        out = copy.deepcopy(records)
        out[1]["label"] = "someone@example.com"
        self.assertIn("an e-mail address is the owner's data", refusal(out))
        out = copy.deepcopy(records)
        out[0]["app"] = "excel"
        self.assertIn("app must be 'word'", refusal(out))
        with self.assertRaises(wm.Invalid):
            wm.validate([{"kind": "contextMenu"}])

    def test_a_record_without_its_place_is_refused(self):
        # a place is part of what a builder builds from: a capture outside the capture profile, and a separator
        # whose strip could not be measured, publish nothing (completion review, gap 1)
        records = inventory()
        for rid in ("word.menus.picture.wrap-text.edit-wrap-points", "word.menus.shape.mini-toolbar.fill",
                    "word.menus.comment", "word.menus.table.mini-toolbar"):
            out = copy.deepcopy(records)
            next(r for r in out if r["id"] == rid).pop("bounds")
            said = refusal(out)
            self.assertIn(f"{rid}: no bounds, so where it stands is not recorded", said)
            self.assertEqual(said.count("no bounds"), 1)
        stripped = [{k: v for k, v in r.items() if k not in ("bounds", "captureProfile")} for r in records]
        self.assertEqual(refusal(stripped).count("no bounds"), len(records))

    def test_the_committed_file_is_whole_measured_and_reads_clean_in_the_layout_comparison(self):
        # the file the repository ships, not a fake: every record has its place, and scripts/check-layout.py,
        # comparing the file with itself, finds nothing under any parent (the two Wrap Text submenus among them)
        import json
        path = SCRIPTS.parent / "design" / "inventory" / "word" / "menus.json"
        records = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(refusal(records), "")
        self.assertEqual([r["id"] for r in records if not isinstance(r.get("bounds"), dict)], [])
        layout = importlib.util.spec_from_file_location("check_layout_for_menus_file", SCRIPTS / "check-layout.py")
        cl = importlib.util.module_from_spec(layout)
        layout.loader.exec_module(cl)
        by_id, children = cl.inventory_layout.index({"word/menus.json": records})
        self.assertIn("word.menus.picture.wrap-text", children)
        self.assertIn("word.menus.shape.wrap-text", children)
        for parent in children:
            findings, paired = cl.compare(parent, by_id, children, copy.deepcopy(records))
            self.assertEqual(findings, [], parent)
            self.assertEqual(paired, len(children[parent]), parent)
        for rid in ("word.menus.picture.wrap-text.separator-4", "word.menus.shape.wrap-text.separator-4"):
            lacking = copy.deepcopy(records)
            next(r for r in lacking if r["id"] == rid).pop("bounds")
            findings, _ = cl.compare(rid.rsplit(".", 1)[0], by_id, children, lacking)
            self.assertEqual([(kind, where) for kind, where, _ in findings], [("unmeasured", rid)])
            self.assertIn(f"{rid}: no bounds", refusal(lacking))

    def test_a_file_whose_items_hang_a_thousand_deep_is_refused_not_a_crash(self):
        # a file is not trusted to be shallow: each record under the one before it, far past Python's stack
        out = copy.deepcopy(inventory())
        parent = "word.menus.comment"
        for n in range(1100):
            rid = f"word.menus.comment.deep-{n}"
            out.append(base(rid, "menuItem", f"Deep {n}", 0, None, parent, controlType="button", itemCount=1))
            parent = rid
        out[-1].pop("itemCount")
        next(r for r in out if r["id"] == "word.menus.comment")["itemCount"] += 1100
        said = refusal(out)
        self.assertIn("word.menus.comment.deep-0: a submenu is recorded open only where the list names it as fixed, "
                      "one level deep", said)
        self.assertIn("word.menus.comment.deep-1098: a submenu is recorded open only", said)
        problems = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", out)
        self.assertEqual(len(problems), 1)
        self.assertIn("one level deep", problems[0])
        self.assertEqual(ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", [])[0].count("is not recorded"), 11)

    def test_duplicate_ids_and_parent_cycle_are_bounded_and_refused(self):
        # D02 T01 §45 plan review gap 3: duplicate IDs forming a cycle under a context menu stay bounded in below().
        out = copy.deepcopy(inventory())
        out.append(base("word.menus.comment.loop-a", "menuItem", "Loop A", 99, None, "word.menus.comment",
                        controlType="button"))
        out.append(base("word.menus.comment.loop-b", "menuItem", "Loop B", 0, None, "word.menus.comment.loop-a",
                        controlType="button"))
        # Duplicate ID pointing back to loop-a under loop-b creates a cycle in `children`.
        out.append(base("word.menus.comment.loop-a", "menuItem", "Loop A dup", 0, None, "word.menus.comment.loop-b",
                        controlType="button"))
        below_code = wm.below.__code__
        budget = len(out) * 50
        steps = 0

        def trace_below(frame, event, arg):
            nonlocal steps
            if event == "line" and frame.f_code is below_code:
                steps += 1
                if steps > budget:
                    raise AssertionError(f"unbounded traversal in below(): exceeded {budget} line steps")
            return trace_below

        previous = sys.gettrace()
        sys.settrace(trace_below)
        try:
            said = refusal(out)
        finally:
            sys.settrace(previous)
        self.assertIn("duplicate record id word.menus.comment.loop-a", said)


def node(role, name="", cls="", enabled=True, **extra):
    """A plain node as the capture makes it; `reads` counts how often its name was fetched."""
    made = {"role": role, "class_name": cls, "enabled": enabled, "rect": (0, 0, 1, 1), "reads": 0, **extra}

    def read():
        made["reads"] += 1
        return name
    made["read"] = read
    return made


class Reading(unittest.TestCase):
    SPEC = wm.by_slug("shape")

    def test_items_groups_separators_and_states(self):
        clipboard = [node("ListItem", "Keep Source Formatting")]
        inner = [node("MenuItem", "Link last used on this PC"), node("Button", "Link")]
        nodes = [
            node("Edit", "Type to search"),
            node("Group", children=[node("MenuItem", "Cut", enabled=False), node("MenuItem", "Copy"),
                                    node("Menu", "Paste Options", cls=wm.GALLERY_CLASS, enabled=False,
                                         kids=clipboard)]),
            node("Group", children=[node("MenuItem", "Edit Points", toggle=wm.UNTICKED),
                                    node("MenuItem", "Synonyms", expandable=True),
                                    node("SplitButton", "Link", expandable=True, kids=inner)]),
            node("Group", children=[node("ListItem", "Square")]),
        ]
        items = wm.menu_items(nodes, self.SPEC)
        self.assertEqual([(i["label"], i["type"]) for i in items], [
            ("Type to search", "editBox"), ("Cut", "button"), ("Copy", "button"), ("Paste Options", "gallery"),
            (wm.SEPARATOR, "separator"), ("Edit Points", "button"), ("Synonyms", "menu"), ("Link", "splitButton"),
            (wm.SEPARATOR, "separator"), ("Square", "galleryItem")])
        by = {i["label"]: i for i in items}
        self.assertIs(by["Cut"]["enabled"], False)
        self.assertIs(by["Copy"]["enabled"], True)
        self.assertNotIn("enabled", by["Paste Options"])  # it follows the clipboard: no state
        self.assertIs(by["Edit Points"]["checked"], False)
        self.assertNotIn("checked", by["Copy"])
        # what stands under a gallery or a split button is this PC's: its name is never fetched
        self.assertEqual([n["reads"] for n in clipboard + inner], [0, 0, 0])

    def test_a_separator_stands_in_the_strip_its_group_keeps_above_its_first_item(self):
        def group(box, first):
            kids = [node("MenuItem", "Cut"), node("MenuItem", "Copy")]
            kids[0]["rect"] = first
            return node("Group", children=kids, rect=box)
        lead = node("Group", children=[node("MenuItem", "Paste")], rect=(2, 69, 222, 100))
        # a menu: the groups touch, and the line stands inside the second, above its first item
        items = wm.menu_items([lead, group((2, 100, 222, 159), (2, 103, 222, 131))], self.SPEC)
        self.assertEqual([i["type"] for i in items], ["button", "separator", "button", "button"])
        self.assertEqual(items[1]["node"], {"rect": (2, 100, 222, 103)})
        # a gallery submenu (Wrap Text): the line stands between the two groups, the second starting at its item
        items = wm.menu_items([lead, group((2, 103, 222, 159), (2, 103, 222, 131))], self.SPEC)
        self.assertEqual(items[1]["node"], {"rect": (2, 100, 222, 103)})
        # groups that were not measured, that overlap, or that leave no strip give no place: none is made up
        for over, box, first in (((2, 69, 222, 100), None, (2, 103, 222, 131)),
                                 ((2, 69, 222, 100), (2, 100, 222, 159), None),
                                 (None, (2, 100, 222, 159), (2, 103, 222, 131)),
                                 ((2, 69, 222, 100), (2, 100, 222, 159), (2, 100, 222, 128)),
                                 ((2, 69, 222, 110), (2, 100, 222, 159), (2, 103, 222, 131)),
                                 ((2, 69, 222, 100), (2, 100, 222, 159), (2, 90, 222, 118))):
            above = node("Group", children=[node("MenuItem", "Paste")], rect=over)
            items = wm.menu_items([above, group(box, first)], self.SPEC)
            self.assertIsNone(items[1]["node"], (over, box, first))

    def test_what_the_rules_do_not_know_is_refused_not_passed_over(self):
        with self.assertRaises(wm.Invalid) as ctx:
            wm.menu_items([node("Group", children=[node("Slider", "Zoom")])], self.SPEC)
        self.assertIn("holds a Slider", str(ctx.exception))
        with self.assertRaises(wm.Invalid) as ctx:  # an open submenu's frame among the items
            wm.menu_items([node("Menu", "", cls=wm.FRAME_CLASS)], self.SPEC)
        self.assertIn("holds a Menu (NetUIToolWindow)", str(ctx.exception))
        with self.assertRaises(wm.Invalid) as ctx:
            wm.menu_items([node("MenuItem", "")], self.SPEC)
        self.assertIn("has no name", str(ctx.exception))

    def test_a_tick_that_cannot_be_read_is_refused_not_recorded_as_off(self):
        for raw in (None, 2, "on"):
            with self.assertRaises(wm.Invalid) as ctx:
                wm.menu_items([node("MenuItem", "Track Changes", toggle=raw)], self.SPEC)
            self.assertIn("whether Track Changes of the Shape menu is ticked could not be read", str(ctx.exception))
            with self.assertRaises(wm.Invalid) as ctx:
                wm.toolbar_items([node("Button", "Bold", toggle=raw)], dict(self.SPEC, unnamed=()))
            self.assertIn("whether Bold of the Shape mini toolbar is on could not be read", str(ctx.exception))

    def test_a_toolbar_names_by_position_what_has_no_name_of_its_own(self):
        font = node("ComboBox", "Calibri, the font of this PC")
        fill = node("MenuItem", "Fill Orange, Accent 2")
        nodes = [node("Button", "Edit with Copilot ", enabled=False), font, node("Button", "Bold", toggle=wm.TICKED),
                 node("SplitButton", "Bullets", toggle=wm.UNTICKED), node("SplitButton", "Font Color"), fill]
        tools = wm.toolbar_items(nodes, dict(self.SPEC, unnamed=("Font", "Fill")))
        self.assertEqual([(t["label"], t["type"], t.get("checked"), t["enabled"]) for t in tools], [
            ("Edit with Copilot", "button", None, False), ("Font", "comboBox", None, True),
            ("Bold", "toggleButton", True, True), ("Bullets", "splitButton", False, True),
            ("Font Color", "splitButton", None, True), ("Fill", "menu", None, True)])
        self.assertEqual((font["reads"], fill["reads"]), (0, 0))
        with self.assertRaises(wm.Invalid) as ctx:
            wm.toolbar_items(nodes, dict(self.SPEC, unnamed=("Font",)))
        self.assertIn("more unnamed controls", str(ctx.exception))
        with self.assertRaises(wm.Invalid) as ctx:
            wm.toolbar_items(nodes, dict(self.SPEC, unnamed=("Font", "Fill", "Outline")))
        self.assertIn("fewer unnamed controls", str(ctx.exception))
        self.assertIn("Outline not seen", str(ctx.exception))
        with self.assertRaises(wm.Invalid):
            wm.toolbar_items([node("Slider", "Zoom")], self.SPEC)

    def test_two_readings_differ_on_a_label_a_state_or_a_choice(self):
        one = [item(("Cut", "button")), item(("Insert", "menu"), [("Rows", "button")])]
        self.assertEqual(wm.signature(one), wm.signature(copy.deepcopy(one)))
        for other in ([item(("Cut", "button", "disabled")), one[1]],
                      [item(("Cut", "button", "unchecked")), one[1]],
                      [one[0], item(("Insert", "menu"), [("Columns", "button")])],
                      [one[1], one[0]]):
            self.assertNotEqual(wm.signature(one), wm.signature(other))

    def test_ids_are_told_apart_and_separators_are_recorded(self):
        items = [item(("Cut", "button")), {"label": wm.SEPARATOR, "type": "separator", "node": None},
                 item(("Cut", "button")), {"label": wm.SEPARATOR, "type": "separator", "node": None}]
        made = wm.records(wm.by_slug("comment"), 10, None, items, None, None, base)
        self.assertEqual([r["id"].rsplit(".", 1)[1] for r in made[1:]], ["cut", "separator", "cut-2", "separator-2"])
        self.assertEqual((made[0]["itemCount"], made[0]["condition"]),
                         (4, "the More thread actions button of a comment's card"))
        self.assertEqual([r.get("controlType") for r in made[1:]], ["button", "separator", "button", "separator"])
        self.assertTrue(all("enabled" not in r for r in made))


class Commands(unittest.TestCase):
    """Command mapping and ribbon-link rules for Word context menus (D02 T01 §44)."""

    def test_committed_menus_and_commands_table_match_inventories(self):
        import json
        committed = json.loads((wm.WORD_INVENTORY / "menus.json").read_bytes().decode("utf-8"))
        self.assertEqual(ci.check_word_menus("design/inventory/word/menus.json", committed), [])
        by_id = {r["id"]: r for r in committed}
        items = [r for r in committed if r["kind"] in ("menuItem", "control")]
        self.assertEqual(set(wm.COMMANDS), {r["id"] for r in items})
        # Same-label parent splitButton and child button map independently (plan review gap 1).
        self.assertEqual(wm.COMMANDS["word.menus.shape.bring-to-front"], ("idMso", "ObjectBringForwardMenu"))
        self.assertEqual(wm.COMMANDS["word.menus.shape.bring-to-front.bring-to-front"],
                         ("reason", "ribbon-submenu-choice"))
        self.assertEqual(by_id["word.menus.shape.bring-to-front"]["idMso"], "ObjectBringForwardMenu")
        self.assertNotIn("idMso", by_id["word.menus.shape.bring-to-front.bring-to-front"])
        self.assertEqual(wm.COMMANDS["word.menus.shape.send-to-back"], ("idMso", "ObjectSendBackwardMenu"))
        self.assertEqual(wm.COMMANDS["word.menus.shape.send-to-back.send-to-back"],
                         ("reason", "ribbon-submenu-choice"))
        # Context-specific Style controls and ambiguous Link item map to their intended ribbon targets.
        self.assertEqual(by_id["word.menus.picture.mini-toolbar.style"]["idMso"], "PictureStylesGallery")
        self.assertEqual(by_id["word.menus.shape.mini-toolbar.style"]["idMso"], "ShapeStylesGallery")
        link_recs = [r for r in items if r["label"] == "Link"]
        self.assertEqual(len(link_recs), 9)
        for rec in link_recs:
            self.assertEqual(rec["idMso"], "InsertLinkGallery", rec["id"])

    def test_unmapped_record_unknown_idmso_and_unknown_reason_are_refused(self):
        records = inventory()
        without_cut = dict(wm.COMMANDS)
        del without_cut["word.menus.text-selected.cut"]
        with unittest.mock.patch.dict(wm.COMMANDS, without_cut, clear=True):
            self.assertIn("word.menus.text-selected.cut: no entry in COMMANDS", refusal(records))
        bad_idmso = dict(wm.COMMANDS)
        bad_idmso["word.menus.text-selected.cut"] = ("idMso", "NotARealWordCommand999")
        with unittest.mock.patch.dict(wm.COMMANDS, bad_idmso, clear=True):
            out = copy.deepcopy(records)
            next(r for r in out if r["id"] == "word.menus.text-selected.cut")["idMso"] = "NotARealWordCommand999"
            self.assertIn("NotARealWordCommand999", refusal(out))
        bad_reason = dict(wm.COMMANDS)
        bad_reason["word.menus.comment.delete-thread"] = ("reason", "made-up-reason")
        with unittest.mock.patch.dict(wm.COMMANDS, bad_reason, clear=True):
            self.assertIn("made-up-reason", refusal(records))

    def test_missing_and_substituted_idmso_are_refused(self):
        records = inventory()
        missing_cut = copy.deepcopy(records)
        next(r for r in missing_cut if r["id"] == "word.menus.text-selected.cut").pop("idMso")
        said = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", missing_cut)
        self.assertEqual(len(said), 1)
        self.assertIn("word.menus.text-selected.cut: missing idMso 'Cut'", said[0])
        swapped = copy.deepcopy(records)
        next(r for r in swapped if r["id"] == "word.menus.text-selected.copy")["idMso"] = "Cut"
        self.assertIn("word.menus.text-selected.copy: idMso is 'Cut', not 'Copy'", refusal(swapped))

    def test_ineligible_reason_and_reason_with_idmso_are_refused(self):
        records = inventory()
        # Ordinary button assigned the separator reason must fail.
        wrong_reason = dict(wm.COMMANDS)
        wrong_reason["word.menus.text-selected.cut"] = ("reason", "separator")
        with unittest.mock.patch.dict(wm.COMMANDS, wrong_reason, clear=True):
            out = copy.deepcopy(records)
            next(r for r in out if r["id"] == "word.menus.text-selected.cut").pop("idMso")
            self.assertIn("word.menus.text-selected.cut: no-command reason 'separator' is not eligible", refusal(out))
        # Ordinary button with a verified command (Copy) assigned context-only-command must fail (round 1 finding 1).
        copy_as_ctx = dict(wm.COMMANDS)
        copy_as_ctx["word.menus.shape.copy"] = ("reason", "context-only-command")
        with unittest.mock.patch.dict(wm.COMMANDS, copy_as_ctx, clear=True):
            out = copy.deepcopy(records)
            next(r for r in out if r["id"] == "word.menus.shape.copy").pop("idMso")
            self.assertIn("word.menus.shape.copy: no-command reason 'context-only-command' is not eligible",
                          refusal(out))
        # Record mapped to a reason carrying an idMso must fail.
        both = copy.deepcopy(records)
        next(r for r in both if r["id"] == "word.menus.comment.delete-thread")["idMso"] = "Cut"
        self.assertIn("word.menus.comment.delete-thread: carries idMso 'Cut' despite no-command reason "
                      "'comment-card-action'", refusal(both))
        # ribbon-submenu-choice must match a child without its own idMso under the parent's ribbon record (finding 4).
        known, ribbon_children, ribbon_no_im = wm.load_command_targets()
        trimmed_no_im = dict(ribbon_no_im)
        trimmed_no_im["ObjectBringForwardMenu"] = frozenset(
            lbl for lbl in ribbon_no_im["ObjectBringForwardMenu"] if lbl != "Bring Forward"
        )
        with self.assertRaises(wm.Invalid) as ctx:
            wm.validate(records, known_idmsos=known, ribbon_children=ribbon_children, ribbon_no_idmso=trimmed_no_im)
        self.assertIn("word.menus.shape.bring-to-front.bring-forward: no-command reason 'ribbon-submenu-choice' "
                      "is not eligible", str(ctx.exception))

    def test_closed_ribbon_control_requires_ribbon_target_and_fixed_choices(self):
        import json
        import tempfile
        records = inventory()
        known, ribbon_children, ribbon_no_im = wm.load_command_targets()
        # Removing BorderStylesGallery from ribbon_children (while keeping it in known_idmsos as if commands.json
        # alone held it) must fail.
        no_ribbon = {k: v for k, v in ribbon_children.items() if k != "BorderStylesGallery"}
        with self.assertRaises(wm.Invalid) as ctx:
            wm.validate(records, known_idmsos=known, ribbon_children=no_ribbon, ribbon_no_idmso=ribbon_no_im)
        self.assertIn("word.menus.table.border-styles: closed control 'BorderStylesGallery' has no target record "
                      "in word/ribbon.json", str(ctx.exception))
        # Replacing BorderStylesGallery's children with a bogus entry must fail naming missing fixed choices (finding 3).
        bogus_choices = dict(ribbon_children)
        bogus_choices["BorderStylesGallery"] = ("Bogus",)
        with self.assertRaises(wm.Invalid) as ctx:
            wm.validate(records, known_idmsos=known, ribbon_children=bogus_choices, ribbon_no_idmso=ribbon_no_im)
        self.assertIn("word.menus.table.border-styles: closed control 'BorderStylesGallery' is missing promised "
                      "fixed choices", str(ctx.exception))
        # Dynamic controls (PasteMenu, InsertLinkGallery) are actively distinguished by validate (finding 5).
        missing_paste_static = dict(ribbon_children)
        missing_paste_static["PasteMenu"] = ("Paste Special...", "Set Default Paste...")
        with self.assertRaises(wm.Invalid) as ctx:
            wm.validate(records, known_idmsos=known, ribbon_children=missing_paste_static,
                        ribbon_no_idmso=ribbon_no_im)
        self.assertIn("fixed static choices (excluding dynamic entries)", str(ctx.exception))
        self.assertIn("Keep Text Only", str(ctx.exception))
        # check_word_menus resolves targets from the sibling inventory directory of `f`, never borrowing from checkout.
        committed = json.loads((wm.WORD_INVENTORY / "menus.json").read_bytes().decode("utf-8"))
        ribbon_data = json.loads((wm.WORD_INVENTORY / "ribbon.json").read_bytes().decode("utf-8"))
        stripped_ribbon = [r for r in ribbon_data if r.get("idMso") != "BorderStylesGallery"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            tmp_menus = tmp_dir / "menus.json"
            tmp_menus.write_bytes((wm.WORD_INVENTORY / "menus.json").read_bytes())
            # Partial sibling directory with commands.json but no ribbon.json must fail naming ribbon.json.
            (tmp_dir / "commands.json").write_bytes((wm.WORD_INVENTORY / "commands.json").read_bytes())
            missing_rib = ci.check_word_menus(str(tmp_menus), committed)
            self.assertEqual(len(missing_rib), 1)
            self.assertIn("ribbon.json", missing_rib[0])
            self.assertIn("is missing", missing_rib[0])
            # Sibling ribbon.json lacking BorderStylesGallery must fail against the sibling dir.
            (tmp_dir / "ribbon.json").write_text(json.dumps(stripped_ribbon), encoding="utf-8")
            said = ci.check_word_menus(str(tmp_menus), committed)
            self.assertEqual(len(said), 1)
            self.assertIn("BorderStylesGallery", said[0])

    def test_load_command_targets_single_stat_and_oserror_translation(self):
        import tempfile
        # 1. Successful load calls stat() exactly once per sibling file (plan review gap 1).
        stat_counts = {"commands.json": 0, "ribbon.json": 0}
        real_stat = Path.stat

        def counting_stat(self_path, *args, **kwargs):
            if self_path.name in stat_counts:
                stat_counts[self_path.name] += 1
            return real_stat(self_path, *args, **kwargs)

        with unittest.mock.patch.object(Path, "stat", counting_stat), \
             unittest.mock.patch.object(Path, "is_file", side_effect=AssertionError("must not call is_file()")):
            wm.load_command_targets(wm.WORD_INVENTORY)
        self.assertEqual(stat_counts, {"commands.json": 1, "ribbon.json": 1})

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            (tmp_dir / "commands.json").write_bytes((wm.WORD_INVENTORY / "commands.json").read_bytes())
            # 2a. Non-regular file (directory) at a sibling path fails with Invalid before any read (plan review gap 2).
            (tmp_dir / "ribbon.json").mkdir()
            with unittest.mock.patch.object(Path, "read_bytes", side_effect=AssertionError("must not read directory")):
                with self.assertRaises(wm.Invalid) as ctx:
                    wm.load_command_targets(tmp_dir)
            self.assertIn("ribbon.json", str(ctx.exception))
            (tmp_dir / "ribbon.json").rmdir()
            (tmp_dir / "ribbon.json").write_bytes((wm.WORD_INVENTORY / "ribbon.json").read_bytes())

            # 2b. FileNotFoundError and PermissionError from stat() translate into Invalid naming the sibling.
            for err_cls in (FileNotFoundError, PermissionError):
                def failing_stat(self_path, *args, _cls=err_cls, **kwargs):
                    if self_path.name == "ribbon.json":
                        raise _cls("injected stat failure")
                    return real_stat(self_path, *args, **kwargs)

                with unittest.mock.patch.object(Path, "stat", failing_stat):
                    with self.assertRaises(wm.Invalid) as ctx:
                        wm.load_command_targets(tmp_dir)
                self.assertIn("ribbon.json", str(ctx.exception))

            # 3. FileNotFoundError and PermissionError during read_bytes() on a fresh uncached directory
            # translate into Invalid naming the affected sibling (plan review gap 3).
            real_read_bytes = Path.read_bytes
            for idx, err_cls in enumerate((FileNotFoundError, PermissionError)):
                fresh_dir = Path(tmp) / f"fresh_{idx}"
                fresh_dir.mkdir()
                (fresh_dir / "commands.json").write_bytes((wm.WORD_INVENTORY / "commands.json").read_bytes())
                (fresh_dir / "ribbon.json").write_bytes((wm.WORD_INVENTORY / "ribbon.json").read_bytes())

                def failing_read(self_path, *args, _cls=err_cls, **kwargs):
                    if self_path.name == "ribbon.json":
                        raise _cls("injected read failure")
                    return real_read_bytes(self_path, *args, **kwargs)

                with unittest.mock.patch.object(Path, "read_bytes", failing_read):
                    with self.assertRaises(wm.Invalid) as ctx:
                        wm.load_command_targets(fresh_dir)
                self.assertIn("ribbon.json", str(ctx.exception))


class Proofing(unittest.TestCase):
    """Proofing submenu rules, two-level Spelling Suggestion shape, and 6-context Synonyms checks (D02 T01 §42)."""

    def test_proofing_items_reads_commands_never_words_and_refuses_bad_shapes(self):
        # Spelling: group 0 holds expandable SplitButton suggestions (0 name reads), group 1 holds plain commands.
        s1 = node("SplitButton", "secret-word-1", expandable=True, rect=(2, 10, 222, 38))
        s2 = node("SplitButton", "secret-word-2", expandable=True, rect=(2, 38, 222, 66))
        g0 = node("Group", children=[s1, s2], rect=(2, 10, 222, 66))
        c1 = node("MenuItem", "Add to Dictionary", rect=(2, 69, 222, 97))
        c2 = node("MenuItem", "Ignore All", rect=(2, 97, 222, 125))
        c3 = node("MenuItem", "See More", rect=(2, 125, 222, 153))
        g1 = node("Group", children=[c1, c2, c3], rect=(2, 66, 222, 153))
        items, sample = wm.proofing_items([g0, g1], wm.by_slug("spelling-error"), "Spelling")
        self.assertEqual((s1["reads"], s2["reads"]), (0, 0))
        self.assertIs(sample, s1)
        self.assertEqual([(i["label"], i["type"], i.get("enabled")) for i in items], [
            ("Spelling Suggestion", "splitButton", True),
            (wm.SEPARATOR, "separator", None),
            ("Add to Dictionary", "button", True),
            ("Ignore All", "button", True),
            ("See More", "button", True),
        ])
        # Synonyms with synonyms: group 0 holds ListItems (0 name reads), group 1 holds Thesaurus...
        w1 = node("ListItem", "secret-synonym-1", rect=(2, 10, 222, 38))
        w2 = node("ListItem", "secret-synonym-2", rect=(2, 38, 222, 66))
        sg0 = node("Group", children=[w1, w2], rect=(2, 10, 222, 66))
        sc1 = node("MenuItem", "Thesaurus...", rect=(2, 69, 222, 97))
        sg1 = node("Group", children=[sc1], rect=(2, 66, 222, 97))
        syn_items, syn_sample = wm.proofing_items([sg0, sg1], wm.by_slug("text-caret"), "Synonyms")
        self.assertEqual((w1["reads"], w2["reads"]), (0, 0))
        self.assertIsNone(syn_sample)
        self.assertEqual([(i["label"], i["type"], i.get("enabled")) for i in syn_items], [
            ("Synonym Suggestions", "gallery", True),
            (wm.SEPARATOR, "separator", None),
            ("Thesaurus...", "button", True),
        ])
        # Synonyms with no suggestions (header/footer): group 0 holds 1 disabled plain MenuItem (0 name reads).
        empty = node("MenuItem", "(No Suggestions)", enabled=False, rect=(2, 10, 222, 38))
        eg0 = node("Group", children=[empty], rect=(2, 10, 222, 38))
        eg1 = node("Group", children=[node("MenuItem", "Thesaurus...", rect=(2, 41, 222, 69))], rect=(2, 38, 222, 69))
        empty_items, empty_sample = wm.proofing_items([eg0, eg1], wm.by_slug("header"), "Synonyms")
        self.assertEqual(empty["reads"], 0)
        self.assertIsNone(empty_sample)
        self.assertEqual([(i["label"], i["type"], i.get("enabled")) for i in empty_items], [
            ("Synonym Suggestions", "gallery", False),
            (wm.SEPARATOR, "separator", None),
            ("Thesaurus...", "button", True),
        ])
        # Malformed shapes are refused by name with 0 reads on any word node or extra command node.
        bad_word = node("MenuItem", "unexpected-word", enabled=True)
        extra_syn_cmd = node("MenuItem", "Unexpected Extra Command")
        syn_t = node("MenuItem", "Thesaurus...")
        toggle_cmd = node("MenuItem", "Thesaurus...", toggle=wm.UNTICKED)
        for label, bad_nodes, phrase in (
            ("Spelling", [g0], "must have 2 groups"),
            ("Spelling", [node("Group", children=[node("SplitButton", "no-exp", expandable=False)]), g1],
             "word group does not match WORDS"),
            ("Synonyms", [node("Group", children=[bad_word]), sg1], "word group does not match WORDS"),
            ("Synonyms", [sg0, node("Group", children=[syn_t, extra_syn_cmd])], "must hold 1 plain MenuItem(s)"),
            ("Synonyms", [sg0, node("Group", children=[toggle_cmd])], "must hold plain MenuItems alone"),
            ("Synonyms", [sg0, node("Group", children=[node("SplitButton", "bad-cmd", expandable=True)])],
             "must hold plain MenuItems alone"),
        ):
            with self.assertRaises(wm.Invalid) as ctx:
                wm.proofing_items(bad_nodes, wm.by_slug("spelling-error" if label == "Spelling" else "text-caret"),
                                  label)
            self.assertIn(label, str(ctx.exception))
            self.assertIn(phrase, str(ctx.exception))
        self.assertEqual((bad_word["reads"], syn_t["reads"], extra_syn_cmd["reads"], toggle_cmd["reads"]), (0, 0, 0, 0))

    def test_suggestion_items_verifies_exact_command_arrangement_before_reading_names(self):
        spec_ = wm.by_slug("spelling-error")
        good_kids = [node("MenuItem", lbl) for lbl in (
            "Read Aloud", "Change All", "Add to AutoCorrect", "AutoCorrect Options..."
        )]
        read = wm.suggestion_items([node("Group", children=good_kids)], spec_, "Spelling")
        self.assertEqual([i["label"] for i in read], [
            "Read Aloud", "Change All", "Add to AutoCorrect", "AutoCorrect Options..."
        ])
        # Unexpected plain-item count (3 or 5), extra group, toggle-capable MenuItem, or non-plain/expandable item:
        # returns None with 0 reads.
        for bad_kids in (
            [node("MenuItem", "Word A"), node("MenuItem", "Word B"), node("MenuItem", "Word C")],
            [node("MenuItem", f"Word {i}") for i in range(5)],
            [node("MenuItem", "A"), node("MenuItem", "B"), node("MenuItem", "C"),
             node("MenuItem", "D", expandable=True)],
            [node("MenuItem", "A", toggle=wm.UNTICKED), node("MenuItem", "B"), node("MenuItem", "C"),
             node("MenuItem", "D")],
            [node("ListItem", "A"), node("MenuItem", "B"), node("MenuItem", "C"), node("MenuItem", "D")],
        ):
            self.assertIsNone(wm.suggestion_items([node("Group", children=bad_kids)], spec_, "Spelling"))
            self.assertEqual([k["reads"] for k in bad_kids], [0] * len(bad_kids))
        two_groups_a = [node("MenuItem", "A"), node("MenuItem", "B")]
        two_groups_b = [node("MenuItem", "C"), node("MenuItem", "D")]
        self.assertIsNone(wm.suggestion_items([node("Group", children=two_groups_a),
                                               node("Group", children=two_groups_b)], spec_, "Spelling"))
        self.assertEqual([k["reads"] for k in two_groups_a + two_groups_b], [0, 0, 0, 0])

    def test_nested_spelling_suggestion_hierarchy_and_wrong_parent_refusal(self):
        records = inventory()
        by_id = {r["id"]: r for r in records}
        sug = by_id["word.menus.spelling-error.spelling.spelling-suggestion"]
        self.assertEqual((sug["controlType"], sug["itemCount"]), ("splitButton", 4))
        # Moving a nested command under Add to Dictionary (wrong parent) must be refused.
        moved = copy.deepcopy(records)
        wrong_parent = next(r for r in moved if r["id"] == "word.menus.spelling-error.spelling.add-to-dictionary")
        wrong_parent["itemCount"] = 1
        moved_child = next(r for r in moved
                           if r["id"] == "word.menus.spelling-error.spelling.spelling-suggestion.read-aloud")
        moved_child["parent"] = wrong_parent["id"]
        next(r for r in moved if r["id"] == sug["id"])["itemCount"] -= 1
        said = refusal(moved)
        self.assertIn("word.menus.spelling-error.spelling.add-to-dictionary: a submenu is recorded open only", said)
        # Opening an unrelated deep submenu (under Table > Insert > Insert Cells...) must still be refused.
        deep = copy.deepcopy(records)
        target = next(r for r in deep if r["id"] == "word.menus.table.insert.insert-cells")
        target["itemCount"] = 1
        deep.append(base(f"{target['id']}.extra", "menuItem", "Extra", 0, None, target["id"], controlType="button"))
        next(r for r in deep if r["id"] == "word.menus.table")["itemCount"] += 1
        self.assertIn("word.menus.table.insert.insert-cells: a submenu is recorded open only", refusal(deep))

    def test_removing_synonyms_commands_from_one_context_is_refused_naming_that_context(self):
        records = inventory()
        for slug, title in (
            ("text-selected", "Text, a word selected"),
            ("text-caret", "Text, a caret in a word"),
            ("table", "Table cell"),
            ("header", "Header"),
            ("footer", "Footer"),
            ("hyperlink", "Hyperlink"),
        ):
            trimmed = without(records, f"word.menus.{slug}.synonyms.thesaurus")
            said = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", trimmed)
            self.assertEqual(len(said), 1, slug)
            self.assertIn(f"word.menus.{slug}: the {title} context must show Thesaurus... (button) under Synonyms",
                          said[0])

    def test_proofing_commands_missing_or_wrong_mapping_refused_by_check_word_menus(self):
        records = inventory()
        # Missing COMMANDS entry for a new proofing command.
        without_ac = dict(wm.COMMANDS)
        del without_ac["word.menus.spelling-error.spelling.spelling-suggestion.autocorrect-options"]
        with unittest.mock.patch.dict(wm.COMMANDS, without_ac, clear=True):
            said = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", records)
            self.assertEqual(len(said), 1)
            self.assertIn("word.menus.spelling-error.spelling.spelling-suggestion.autocorrect-options: no entry in "
                          "COMMANDS", said[0])
        # Wrong idMso on a proofing command.
        wrong_idmso = copy.deepcopy(records)
        next(r for r in wrong_idmso if r["id"] == "word.menus.text-caret.synonyms.thesaurus")["idMso"] = "Cut"
        said = ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", wrong_idmso)
        self.assertEqual(len(said), 1)
        self.assertIn("word.menus.text-caret.synonyms.thesaurus: idMso is 'Cut', not 'Thesaurus'", said[0])


if __name__ == "__main__":
    unittest.main()
