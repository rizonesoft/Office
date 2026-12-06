# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""scripts/capture-ui.py: UI Automation trees become inventory records, facts only, with safe launch and closing."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import unittest.mock

SCRIPTS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("capture_ui", SCRIPTS / "capture-ui.py")
cu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cu)


def _never_start(exe):
    raise AssertionError(f"a test tried to start {exe}")


cu.start_process = _never_start  # every launch in these tests is injected; a real program must never start
spec = importlib.util.spec_from_file_location("check_inventory", SCRIPTS / "check-inventory.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

BUILD = "16.0.20625.20174"
IDS = {"TabHome", "PasteMenu", "Paste", "Cut", "Bold", "FontDialog", "QuickStylesGallery", "ChangeCaseGallery"}


class E:
    """A fake UI Automation element that yields fresh wrapper instances on traversal while preserving runtime_id."""
    counter = 0

    def __init__(self, ctype, name="", aid="", key="", cls="", rect=(0, 0, 10, 10), kids=(), toggle=False, is_offscreen=False):
        self.control_type, self.name, self.automation_id, self.access_key = ctype, name, aid, key
        self.class_name, self.rect, self.kids, self.toggle = cls, rect, list(kids), toggle
        self.is_offscreen = is_offscreen
        E.counter += 1
        self.rid = (E.counter,)

    @classmethod
    def _wrap(cls, other):
        t = type(other)
        w = t.__new__(t)
        w.__dict__ = other.__dict__
        return w

    def children(self):
        return (E._wrap(k) for k in self.kids)

    def can_toggle(self):
        return self.toggle

    def is_selected(self):
        return self.__dict__.get("selected", False)

    def runtime_id(self):
        return self.rid


def home():
    paste = E("SplitButton", "Paste", key="Alt, H, V", rect=(20, 82, 62, 158),
              kids=[E("Button", "Paste", "Paste"), E("MenuItem", "More Options", "PasteMenu_Dropdown")])
    clipboard = E("Group", "Clipboard", key="Alt, H, Z L", kids=[paste, E("Button", "Cut", "Cut", "Alt, H, X")])
    font = E("Group", "Font", key="Alt, H, Z F", kids=[
        E("ComboBox", "Font", "Font", kids=[E("Edit", "Font"), E("Button", "Open")]),
        E("Button", "Bold", "Bold", "Alt, H, 1", rect=(104, 122, 128, 146), toggle=True),
        E("MenuItem", "Change Case", "ChangeCaseGallery", "Alt, H, 7"),
        E("Button", "Font...", "FontDialog", "Alt, H, F N", cls="NetUISimpleButton")])
    styles = E("Group", "Styles", key="Alt, H, Z S", kids=[E("Group", "Styles", kids=[E("MenuItem", "", "QuickStylesGallery")])])
    addin = E("Group", "Adobe Acrobat", kids=[E("Button", "Create PDF", "AcrobatCreate")])
    lower = E("Pane", "Lower Ribbon", kids=[E("Group", "Home", kids=[clipboard, font, styles, addin])])
    tab = E("TabItem", "Home", "TabHome", "Alt, H", rect=(58, 48, 113, 78))
    return tab, lower


class Walk(unittest.TestCase):
    def records(self, origin=None):
        tab, lower = home()
        ctx = cu.Context("word", BUILD, IDS, origin=origin)
        return cu.walk_tab(tab, 0, lower, ctx), ctx

    def test_tab_groups_and_controls_with_facts_only(self):
        recs, ctx = self.records()
        by = {r["label"]: r for r in recs}
        self.assertEqual((by["Home"]["kind"], by["Home"]["idMso"], by["Home"]["keytip"]), ("tab", "TabHome", "H"))
        self.assertEqual((by["Paste"]["controlType"], by["Paste"]["idMso"], by["Paste"]["keytip"]),
                         ("splitButton", "PasteMenu", "V"))
        self.assertEqual((by["Bold"]["controlType"], by["Bold"]["keytip"]), ("toggleButton", "1"))
        self.assertEqual(by["Font..."]["controlType"], "dialogLauncher")
        self.assertEqual(by["Change Case"]["controlType"], "gallery")
        self.assertEqual([r["label"] for r in recs if r.get("parent") == "word.home.styles"], ["Styles"])
        self.assertEqual(by["Font"]["controlType"], "comboBox")  # its Edit and Open parts are not controls
        self.assertNotIn("Open", by)
        self.assertEqual([r["label"] for r in recs if r["kind"] == "group"], ["Clipboard", "Font", "Styles"])
        self.assertEqual(ctx.skipped, ["group 'Adobe Acrobat' on 'Home': no control the baseline knows, so its "
                                       "provenance is unverified"])
        aside = {r["label"]: r for r in ctx.unverified}
        self.assertEqual((aside["Adobe Acrobat"]["kind"], aside["Create PDF"]["uiaId"], aside["Create PDF"]["baselineMissing"]),
                         ("group", "AcrobatCreate", True))
        self.assertNotIn("Create PDF", by)
        self.assertEqual((by["Bold"]["uiaId"], by["Paste"].get("uiaId")), ("Bold", None))
        self.assertEqual({r["source"] for r in recs}, {f"uia:{BUILD}"})
        self.assertFalse(any("bounds" in r for r in recs))

    def test_bounds_and_size_only_under_the_profile(self):
        recs, _ = self.records(origin=(0, 0))
        by = {r["label"]: r for r in recs}
        self.assertEqual(by["Paste"]["bounds"], {"x": 20, "y": 82, "width": 42, "height": 76})
        self.assertEqual((by["Paste"]["size"], by["Bold"]["size"]), ("large", "small"))
        self.assertTrue(all(r.get("captureProfile") == "fhd-100" for r in recs if "bounds" in r))

    def test_a_tab_without_an_identifier_is_set_aside_with_its_groups(self):
        for tab, expected_why in ((E("TabItem", "Acrobat"), "no identifier"),
                                  (E("TabItem", "Acrobat", "ThirdPartyTab"), "identifier 'ThirdPartyTab' is not in the baseline")):
            ctx = cu.Context("word", BUILD, IDS)
            lower = E("Pane", kids=[E("Group", "Acrobat", kids=[E("Group", "Create", kids=[E("Button", "Bold", "Bold")])])])
            self.assertEqual(cu.walk_tab(tab, 9, lower, ctx), [])
            self.assertIn(expected_why, ctx.skipped[0])
            self.assertEqual([(r["kind"], r["baselineMissing"], r.get("idMso")) for r in ctx.unverified],
                             [("tab", True, None), ("group", True, None), ("control", True, "Bold")])

    def test_unverified_records_pass_the_checker(self):
        recs, ctx = self.records()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory" / "word" / "unverified.json"  # its groups hang off the main capture's tab
            path.parent.mkdir(parents=True)
            (path.parent / "ribbon.json").write_text(cu.render(recs), encoding="utf-8")
            path.write_text(cu.render(ctx.unverified), encoding="utf-8")
            self.assertEqual(ci.check([str(path)], inventory=path.parent.parent), [])

    def test_records_pass_the_inventory_checker(self):
        for origin in (None, (0, 0)):
            recs, _ = self.records(origin)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "inventory" / "word" / "ribbon.json"
                path.parent.mkdir(parents=True)
                path.write_text(cu.render(recs), encoding="utf-8")
                self.assertEqual(ci.check([str(path.parent.parent)], inventory=path.parent.parent), [])

    def test_screentip_text_is_never_read(self):
        source = (SCRIPTS / "capture-ui.py").read_text(encoding="utf-8")
        self.assertNotIn("GetPixel", source)  # owner decision 2026-10-20: the theme is not part of the profile
        for prop in ("CurrentHelpText", "CurrentFullDescription", "HelpTextProperty", "FullDescriptionProperty"):
            self.assertNotIn(prop, source)
        self.assertFalse([n for n in dir(cu.Element) if "help" in n.lower() or "description" in n.lower()])

    def test_keytips_and_ids(self):
        self.assertEqual([cu.keytip(k) for k in ("Alt, H, F P", "Alt, H", "Alt, H, C 1", "")], ["FP", "H", "C1", None])
        ids = cu.Ids()
        self.assertEqual([ids.make("word.home", x) for x in ("Font", "Font...", "Font 2")],
                         ["word.home.font", "word.home.font-2", "word.home.font-2-2"])
        ids = cu.Ids()
        self.assertEqual([ids.make("word.home.font", "Font", "Font"), ids.make("word.home.font", "Font...", "FontDialog")],
                         ["word.home.font.font", "word.home.font.font-fontdialog"])


class Merge(unittest.TestCase):
    def test_hand_written_fields_survive_and_positions_refresh(self):
        old = [{"id": "word.home.font.bold", "label": "Bold", "order": 3, "behaviour": "Ours.", "source": "uia:1.2.3.4",
                "bounds": {"x": 1, "y": 1, "width": 1, "height": 1}},
               {"id": "word.home.font.cut", "label": "Cut", "order": 4, "behaviour": "Cuts.",
                "source": "uia:16.0.20430.20182", "capturedFrom": "16.0.20430.20182"},
               {"id": "word.home.gone", "label": "Gone", "behaviour": "Kept."}]
        new = [{"id": "word.home.font.bold", "label": "Bold", "order": 5, "source": f"uia:{BUILD}",
                "bounds": {"x": 9, "y": 9, "width": 9, "height": 9}, "captureProfile": "fhd-100"},
               {"id": "word.home.font.cut", "label": "Cut", "order": 6, "source": f"uia:{BUILD}",
                "capturedFrom": BUILD},
               {"id": "word.home.font.italic", "label": "Italic", "order": 7}]
        out = {r["id"]: r for r in cu.merge(old, new)}
        bold, cut = out["word.home.font.bold"], out["word.home.font.cut"]
        self.assertEqual((bold["behaviour"], bold["source"], bold["order"], bold["bounds"]["x"]), ("Ours.", "uia:1.2.3.4", 5, 9))
        self.assertEqual((cut["behaviour"], cut["source"], cut["capturedFrom"], cut["order"]),
                         ("Cuts.", f"uia:{BUILD}", BUILD, 6))
        self.assertIn("word.home.gone", out)
        self.assertIn("word.home.font.italic", out)

    def test_annotations_follow_the_control_not_the_encounter_order(self):
        old = [{"id": "word.v.g.x", "parent": "word.v.g", "uiaId": "First", "label": "X", "behaviour": "About First."},
               {"id": "word.v.g.x-2", "parent": "word.v.g", "uiaId": "Second", "label": "X", "behaviour": "About Second."}]
        # A later build lists the two the other way round, so the ids a fresh capture hands out are swapped.
        new = [{"id": "word.v.g.x", "parent": "word.v.g", "uiaId": "Second", "label": "X", "order": 0},
               {"id": "word.v.g.x-2", "parent": "word.v.g", "uiaId": "First", "label": "X", "order": 1}]
        out = cu.merge(old, new)
        self.assertEqual({r["uiaId"]: (r["behaviour"], r["order"]) for r in out},
                         {"First": ("About First.", 1), "Second": ("About Second.", 0)})
        self.assertEqual(len(out), 2)

    def test_children_follow_their_parent_through_a_remapped_id(self):
        old = [{"id": "word.v.g.x", "parent": "word.v.g", "uiaId": "First", "label": "X", "behaviour": "About First."},
               {"id": "word.v.g.x-2", "parent": "word.v.g", "uiaId": "Second", "label": "X"}]
        new = [{"id": "word.v.g.x", "parent": "word.v.g", "uiaId": "Second", "label": "X"},
               {"id": "word.v.g.x.item", "parent": "word.v.g.x", "label": "Item"},
               {"id": "word.v.g.x-2", "parent": "word.v.g", "uiaId": "First", "label": "X"}]
        unverified = [{"id": "word.v.g.addin", "parent": "word.v.g.x", "label": "Addin", "baselineMissing": True},
                      {"id": "word.v.g.addin.btn", "parent": "word.v.g.addin", "label": "Btn", "baselineMissing": True}]
        out = {r["id"]: r for r in cu.merge(old, new, unverified)}
        item = next(r for r in out.values() if r["label"] == "Item")
        self.assertEqual(item["parent"], "word.v.g.x-2")  # Second keeps its own id, and its new item hangs under it
        self.assertEqual(unverified[0]["parent"], "word.v.g.x-2")  # Sidecar parent is remapped to the retained ID
        self.assertEqual(out["word.v.g.x"]["behaviour"], "About First.")

    def test_a_new_control_on_a_taken_id_is_kept_under_its_own(self):
        old = [{"id": "word.home.g.x", "parent": "word.home.g", "uiaId": "Old", "label": "X", "behaviour": "Old one."}]
        new = [{"id": "word.home.g.x", "parent": "word.home.g", "uiaId": "New", "label": "X"}]
        out = cu.merge(old, new)
        self.assertEqual(sorted((r["id"], r["uiaId"]) for r in out),
                         [("word.home.g.x", "Old"), ("word.home.g.x-2", "New")])


class Profile(unittest.TestCase):
    GOOD = {"window": (-1928, 1072, 8, 2120), "dpi": 96, "zoomed": True}
    MONITOR = {"rect": (-1920, 1080, 0, 2160), "dpi": 96}

    def test_all_values_hold(self):
        self.assertEqual(cu.profile_problems(self.GOOD, self.MONITOR, 1033, 120), [])

    def test_each_value_is_checked(self):
        cases = [(dict(self.GOOD, dpi=144), self.MONITOR, 1033, 120, "DPI"),
                 (dict(self.GOOD, zoomed=False), self.MONITOR, 1033, 120, "maximised"),
                 (self.GOOD, None, 1033, 120, "no display"),
                 (dict(self.GOOD, window=(0, 0, 3840, 2160)), self.MONITOR, 1033, 120, "not on"),
                 (self.GOOD, self.MONITOR, 1036, 120, "language"),
                 (self.GOOD, self.MONITOR, 1033, 20, "ribbon")]
        for state, monitor, lang, height, word in cases:
            problems = cu.profile_problems(state, monitor, lang, height)
            self.assertTrue(any(word in p for p in problems), (word, problems))

    def test_the_profile_display_is_found(self):
        mons = [{"rect": (0, 0, 3840, 2160), "dpi": 144}, self.MONITOR]
        self.assertEqual(cu.profile_monitor(mons), self.MONITOR)
        self.assertIsNone(cu.profile_monitor(mons[:1]))


class Popups(unittest.TestCase):
    def test_items_are_read_once_from_nested_menus(self):
        items = [E("ListItem", "Underline"), E("ListItem", "Double underline"), E("MenuItem", "More Underlines...")]
        inner = E("Menu", "Underline", kids=items)
        outer = E("Menu", "Underline", kids=[inner] + items)  # Office repeats the same elements one level up
        shell = E("Menu", "Underline")  # Word puts an empty Menu first
        root = E("Window", "Doc", kids=[E("Pane", "Lower Ribbon"), shell, outer])
        self.assertEqual([i.name for i in cu.popup_items(root)], ["Underline", "Double underline", "More Underlines..."])

    def test_a_menu_still_rebuilding_is_read_again(self):
        calls = []

        class Flaky(E):
            def children(self):
                calls.append(1)
                if len(calls) <= 2:
                    raise cu.Gone("element not available")
                return iter(self.kids)

        root = Flaky("Window", kids=[E("Menu", "Paste", kids=[E("MenuItem", "Keep Text Only")])])
        real = cu.time.sleep
        cu.time.sleep = lambda s: None
        try:
            self.assertEqual([i.name for i in cu.popup_items(root)], ["Keep Text Only"])
        finally:
            cu.time.sleep = real

    def test_a_popup_that_never_stabilises_is_refused(self):
        step = [0]

        class GrowingMenu(E):
            def children(self):
                step[0] += 1
                return iter([E("MenuItem", f"Item {i}") for i in range(1, min(step[0], 4) + 1)])

        root = E("Window", "Doc", kids=[GrowingMenu("Menu", "Styles")])
        clock = [0.0]

        def fake_monotonic():
            val = clock[0]
            clock[0] += 1.0  # 4 readings before 4.0s deadline expires, each with 1, 2, 3, 4 items
            return val

        real_sleep, real_mono = cu.time.sleep, cu.time.monotonic
        cu.time.sleep = lambda s: None
        cu.time.monotonic = fake_monotonic
        try:
            with self.assertRaises(cu.Refused) as err:
                cu.popup_items(root, label="Styles")
            self.assertIn("did not stabilise", str(err.exception))
        finally:
            cu.time.sleep, cu.time.monotonic = real_sleep, real_mono

    def test_a_popup_that_reports_collapsed_while_open_is_closed_again(self):
        class Drop:
            def __init__(self, stubborn):
                self.open, self.calls, self.stubborn = True, [], stubborn

            def expand_state(self):
                return 1  # never trusted: this drop-down claims to be expanded even when it is closed

            def expand(self):
                self.calls.append("expand")

            def collapse(self):
                self.calls.append("collapse")
                if self.calls.count("expand") >= 1 and not self.stubborn:
                    self.open = False

        drop = Drop(stubborn=False)
        cu.wait_for, real = (lambda test, seconds=0, step=0: test()), cu.wait_for
        try:
            cu.close_popup(drop, lambda: drop.open, "Underline")
            self.assertEqual(drop.calls, ["collapse", "expand", "collapse"])
            stuck = Drop(stubborn=True)
            with self.assertRaises(cu.Refused):
                cu.close_popup(stuck, lambda: stuck.open, "Underline")
        finally:
            cu.wait_for = real
        self.assertEqual(cu.expand_items({"id": "word.home.font.underline"}, None, [E("ListItem", "Wave"), E("ListItem", "")],
                                         cu.Context("word", BUILD, set()))[0]["controlType"], "galleryItem")


class FakeApp:
    def __init__(self, count):
        self.count, self.quit, self.quit_args, self.made = count, False, [], []
        app = self

        class Docs:
            @property
            def Count(self):
                return app.count

            def Add(self, *args):
                app.count += 1
                doc = Doc()
                app.made.append(doc)
                return doc

        class Doc:
            closed = False

            def __init__(self):
                self.close_args = []

            def Close(self, *args, **kwargs):
                self.close_args.append((args, kwargs))
                if not args and not kwargs and not bool(getattr(self, "Saved", True)):
                    raise RuntimeError("prompt to save unsaved changes")
                self.closed = True
                app.count -= 1

        self.Workbooks = self.Projects = self.Presentations = self.Documents = Docs()
        self.Visible = False

    def FileNew(self):
        return self.Projects.Add()

    def Quit(self, *args, **kwargs):
        self.quit_args.append((args, kwargs))
        if not args and not kwargs and any(
            not getattr(d, "closed", False) and not bool(getattr(d, "Saved", True)) for d in self.made
        ):
            raise RuntimeError("prompt to save unsaved changes")
        self.quit = True


class Proc:
    def __init__(self, pid, require_window_close=False):
        self.pid, self.closed = pid, False
        self.require_window_close = require_window_close
        self.window_closed = False

    def exited(self, seconds):
        return self.window_closed if self.require_window_close else True

    def close(self):
        self.closed = True


class Launch(unittest.TestCase):
    REAL_WIN = cu.Win

    def make_win(self, pid=7, hwnd=5, class_name="PPTFrameClass", proc=None):
        import ctypes
        import ctypes.wintypes
        win = self.REAL_WIN.__new__(self.REAL_WIN)
        win.ct, win.wt = ctypes, ctypes.wintypes
        win.posted = []
        win.windows = {hwnd: {"pid": pid, "class": class_name, "visible": True, "valid": True}}

        class FakeUser32:
            def GetAncestor(_self, h, _flags):
                return h

            def IsWindow(_self, h):
                return bool(win.windows.get(int(h), {}).get("valid", False))

            def IsWindowVisible(_self, h):
                return bool(win.windows.get(int(h), {}).get("visible", False))

            def GetWindowThreadProcessId(_self, h, ptr):
                owner_pid = int(win.windows.get(int(h), {}).get("pid", 0))
                ctypes.cast(ptr, ctypes.POINTER(ctypes.wintypes.DWORD)).contents.value = owner_pid
                return 1

            def GetClassNameW(_self, h, buf, _max_count):
                cls_val = str(win.windows.get(int(h), {}).get("class", ""))
                buf.value = cls_val
                return len(cls_val)

            def EnumWindows(_self, cb, lparam):
                for h in list(win.windows):
                    if not cb(h, lparam):
                        break
                return 1

            def PostMessageW(_self, h, msg, wparam, lparam):
                rec = (int(h), int(msg), int(wparam), int(lparam))
                win.posted.append(rec)
                if proc is not None and rec == (hwnd, 0x0010, 0, 0):
                    proc.window_closed = True
                return 1

        win.user32 = FakeUser32()
        return win

    def launched(self, app, key="powerpoint", started=7, window_pid=7):
        real = cu.Launched.running, cu.Win
        cu.Launched.running = staticmethod(lambda exe: False)
        cls_name = "PPTFrameClass" if key == "powerpoint" else "JWinproj-WhimperMainClass" if key == "project" else "OpusApp"
        proc = Proc(window_pid, require_window_close=(key == "powerpoint"))
        win = self.make_win(pid=window_pid, hwnd=5, class_name=cls_name, proc=proc)
        cu.Win = lambda: win
        app.HWND = 5
        app.ActiveWindow = type("AW", (), {"Hwnd": 5})()
        try:
            return cu.Launched(key, dispatch=lambda progid: app, starter=lambda exe: started,
                               owner=lambda hwnd, exe: proc, win=win)
        finally:
            cu.Launched.running, cu.Win = real

    def test_an_instance_that_already_holds_documents_is_never_used_or_closed(self):
        app = FakeApp(count=1)
        real = cu.Launched.running, cu.Win
        cu.Launched.running = staticmethod(lambda exe: False)
        try:
            with self.assertRaises(cu.Unsafe):
                cu.Launched("word", dispatch=lambda progid: app, owner=lambda hwnd, exe: Proc(7))
        finally:
            cu.Launched.running, cu.Win = real
        self.assertEqual((app.count, app.quit, app.made), (1, False, []))

    def test_an_empty_instance_from_another_process_is_never_used(self):
        app = FakeApp(count=0)
        with self.assertRaises(cu.Unsafe):
            self.launched(app, started=7, window_pid=99)  # the operator's PowerPoint answered the COM call
        self.assertEqual((app.count, app.quit, app.made), (0, False, []))

    def test_project_is_refused_until_ownership_can_be_proven(self):
        class ProjectOnlyApp:
            """A Project COM stand-in whose Project items have no .Close() method, exposing per-project .Windows."""

            def __init__(self, with_windows=True):
                self.quit = False
                self.Visible = False
                self.made = []
                self.ActiveProject = None
                self.file_close_calls = []
                app = self

                class ProjItem:
                    def __init__(self, name="Project1", saved=True, path=""):
                        self.Name = name
                        self.FullName = f"{path}\\{name}" if path else name
                        self.Path = path
                        self.Saved = saved
                        self.closed = False
                        proj = self

                        class ProjWin:
                            def Close(self):
                                proj.closed = True

                        class ProjWins:
                            @property
                            def Count(self):
                                return 0 if proj.closed else 1

                            def Item(self, idx):
                                if idx != 1 or proj.closed:
                                    raise IndexError(idx)
                                return ProjWin()

                        if with_windows:
                            self.Windows = ProjWins()

                self._proj_cls = ProjItem

                class Projs:
                    @property
                    def Count(self):
                        return sum(1 for p in app.made if not p.closed)

                    def Item(self, idx):
                        open_projs = [p for p in app.made if not p.closed]
                        return open_projs[idx - 1]

                self.Projects = Projs()

            def FileNew(self):
                p = self._proj_cls(f"Project{len(self.made) + 1}", saved=True, path="")
                self.made.append(p)
                self.ActiveProject = p
                return True

            def FileCloseEx(self, save_type=0):
                self.file_close_calls.append((save_type, self.ActiveProject))
                if self.ActiveProject is not None:
                    self.ActiveProject.closed = True
                    open_projs = [p for p in self.made if not p.closed]
                    self.ActiveProject = open_projs[-1] if open_projs else None

            def Quit(self, SaveChanges=None):
                self.quit = True

        real = cu.Launched.running, cu.Win, cu.wait_for
        cu.Launched.running = staticmethod(lambda exe: False)
        cu.Win = lambda: type("W", (), {"top": lambda self, h: h, "main_window": lambda self, pid, cls=None: None})()
        cu.wait_for = lambda fn, seconds=0, step=0: fn()
        try:
            windowless_proj = ProjectOnlyApp()
            with self.assertRaises(cu.Unsafe):
                cu.Launched(
                    "project",
                    dispatch=lambda progid: windowless_proj,
                    starter=lambda exe: 7,
                    owner=lambda hwnd, exe: Proc(7),
                )
            self.assertEqual((windowless_proj.Projects.Count, windowless_proj.quit, windowless_proj.made), (0, False, []))
            # Owned blank project closes cleanly through its own target-bound Windows collection without calling FileCloseEx.
            owned_proj = ProjectOnlyApp()
            launched_proj = self.launched(owned_proj, key="project", started=7, window_pid=7)
            self.assertEqual(len(owned_proj.made), 1)
            launched_proj.close()
            self.assertEqual(
                (owned_proj.made[0].closed, owned_proj.quit, owned_proj.Projects.Count, owned_proj.file_close_calls),
                (True, True, 0, []),
            )
            # If the operator opens/activates a foreign unsaved project during capture, target-bound window close never
            # touches the foreign project or calls FileCloseEx, and close() refuses to quit the shared instance.
            shared_proj = ProjectOnlyApp()
            launched_shared = self.launched(shared_proj, key="project", started=7, window_pid=7)
            foreign = shared_proj._proj_cls("OperatorSchedule.mpp", saved=False, path="C:\\Work")
            shared_proj.made.append(foreign)
            shared_proj.ActiveProject = foreign
            with self.assertRaises(cu.Refused):
                launched_shared.close()
            self.assertFalse(foreign.closed)
            self.assertEqual(shared_proj.file_close_calls, [])
            self.assertFalse(shared_proj.quit)
            # A project item with neither .Close() nor .Windows is refused without falling back to FileCloseEx(0).
            no_target_proj = ProjectOnlyApp(with_windows=False)
            launched_no_target = self.launched(no_target_proj, key="project", started=7, window_pid=7)
            with self.assertRaises(cu.Refused):
                launched_no_target.close()
            self.assertFalse(no_target_proj.made[0].closed)
            self.assertEqual(no_target_proj.file_close_calls, [])
            self.assertFalse(no_target_proj.quit)
        finally:
            cu.Launched.running, cu.Win, cu.wait_for = real

    def test_an_instance_whose_documents_cannot_be_counted_is_left_running(self):
        app = FakeApp(count=0)
        launched = self.launched(app)

        def broken():
            raise OSError("RPC call failed")

        launched.open_documents = broken
        with self.assertRaises(cu.Refused):
            launched.close()
        self.assertFalse(app.quit)

    def test_only_the_tools_own_document_is_closed_and_a_shared_instance_is_left_running(self):
        app = FakeApp(count=0)
        launched = self.launched(app, key="word")
        app.count += 1  # the operator opens a document in the instance while the capture runs
        with self.assertRaises(cu.Refused):
            launched.close()
        self.assertEqual((app.made[0].closed, app.made[0].close_args, app.quit, app.count), (True, [((), {})], False, 1))
        # In PowerPoint, Presentation.Close() discards unsaved edits without prompting, so per-presentation close is
        # never called: when a second presentation is open, both presentations and PowerPoint are left open; when only
        # the tool's unmodified blank presentation is open, Application.Quit() closes it without calling doc.Close().
        ppt_shared = FakeApp(count=0)
        launched_ppt_shared = self.launched(ppt_shared, key="powerpoint")
        ppt_shared.count += 1
        with self.assertRaises(cu.Refused):
            launched_ppt_shared.close()
        self.assertEqual(
            (ppt_shared.made[0].closed, ppt_shared.made[0].close_args, ppt_shared.quit, ppt_shared.count),
            (False, [], False, 2),
        )
        for key in ("word", "excel", "visio"):
            quiet = FakeApp(count=0)
            quiet.Hwnd = 5
            quiet.WindowHandle32 = 5
            self.launched(quiet, key=key).close()
            self.assertTrue(quiet.quit)
            self.assertEqual(quiet.quit_args, [((), {})])
            self.assertEqual(quiet.made[0].close_args, [((), {})])
            self.assertNotIn("Saved", quiet.made[0].__dict__)
        quiet_ppt = FakeApp(count=0)
        launched_quiet_ppt = self.launched(quiet_ppt, key="powerpoint")
        launched_quiet_ppt.close()
        self.assertFalse(quiet_ppt.quit)
        self.assertEqual(quiet_ppt.quit_args, [])
        self.assertEqual(quiet_ppt.made[0].close_args, [])
        self.assertFalse(quiet_ppt.made[0].closed)
        self.assertEqual(launched_quiet_ppt.closed_window_hwnds, [5])
        self.assertEqual(launched_quiet_ppt._win.posted, [(5, 0x0010, 0, 0)])
        self.assertTrue(launched_quiet_ppt.proc.window_closed)
        self.assertNotIn("Saved", quiet_ppt.made[0].__dict__)

        emerg_ppt = FakeApp(count=0)
        launched_emerg_ppt = self.launched(emerg_ppt, key="powerpoint")
        launched_emerg_ppt._marshal_app(emerg_ppt)
        launched_emerg_ppt._marshaled_docs = [("direct", emerg_ppt.made[0], None)]
        emerg_errs = launched_emerg_ppt._emergency_close_com()
        self.assertEqual(emerg_errs, [])
        self.assertTrue(launched_emerg_ppt._emergency_quitted)
        self.assertEqual(launched_emerg_ppt.closed_window_hwnds, [5])
        self.assertEqual(launched_emerg_ppt._win.posted, [(5, 0x0010, 0, 0)])
        self.assertFalse(emerg_ppt.quit)

        # Missing, replaced, mismatched, or recycled PowerPoint window handles refuse both _emergency_close_com() and
        # close() without posting WM_CLOSE or calling Quit().
        def mutate_missing_com_handles(l_inst, a_inst):
            a_inst.ActiveWindow = None
            a_inst.HWND = None

        def mutate_zero_active_hwnd(l_inst, a_inst):
            a_inst.ActiveWindow.Hwnd = 0

        def mutate_replaced_active_hwnd(l_inst, a_inst):
            a_inst.ActiveWindow.Hwnd = 9

        def mutate_replaced_app_hwnd(l_inst, a_inst):
            a_inst.HWND = 9

        def mutate_replaced_process_windows(l_inst, a_inst):
            l_inst._win.windows = {9: {"pid": 7, "class": "PPTFrameClass", "visible": True, "valid": True}}

        def mutate_extra_process_window(l_inst, a_inst):
            l_inst._win.windows[9] = {"pid": 7, "class": "PPTFrameClass", "visible": True, "valid": True}

        def mutate_destroyed_window(l_inst, a_inst):
            l_inst._win.windows[5]["valid"] = False

        def mutate_recycled_pid(l_inst, a_inst):
            l_inst._win.windows[5]["pid"] = 99

        def mutate_recycled_class(l_inst, a_inst):
            l_inst._win.windows[5]["class"] = "Notepad"

        for mutator in (
            mutate_missing_com_handles,
            mutate_zero_active_hwnd,
            mutate_replaced_active_hwnd,
            mutate_replaced_app_hwnd,
            mutate_replaced_process_windows,
            mutate_extra_process_window,
            mutate_destroyed_window,
            mutate_recycled_pid,
            mutate_recycled_class,
        ):
            for mode in ("emergency", "close"):
                bad_win_app = FakeApp(count=0)
                bad_win_launched = self.launched(bad_win_app, key="powerpoint")
                mutator(bad_win_launched, bad_win_app)
                if mode == "emergency":
                    bad_win_launched._marshal_app(bad_win_app)
                    bad_win_launched._marshaled_docs = [("direct", bad_win_app.made[0], None)]
                    bad_errs = bad_win_launched._emergency_close_com()
                    self.assertTrue(bad_errs, f"expected errors for {mutator.__name__} in {mode}")
                    self.assertFalse(bad_win_launched._emergency_quitted)
                else:
                    with self.assertRaises(cu.Refused, msg=f"expected Refused for {mutator.__name__} in {mode}"):
                        bad_win_launched.close()
                self.assertEqual(bad_win_launched._win.posted, [])
                self.assertEqual(bad_win_launched.closed_window_hwnds, [])
                self.assertFalse(bad_win_app.quit)
        # If an intervening edit flips Saved=False AFTER the initial Saved inspection succeeds (on the Name read at the
        # end of _is_unmodified_blank_doc, after Saved was already read as True), or during _release_marshaled_app,
        # neither doc.Close() nor app.Quit() nor WM_CLOSE discards work on either normal or emergency cleanup.
        for key in ("word", "excel", "powerpoint", "visio"):
            interleaved = FakeApp(count=0)
            interleaved.Hwnd = 5
            interleaved.WindowHandle32 = 5
            launched_interleaved = self.launched(interleaved, key=key)
            doc = interleaved.made[0]

            class DirtyAfterSavedInspectDoc:
                def __init__(self, inner):
                    self._inner = inner
                    self._saved = True
                    self.Path = ""
                    self.FullName = "Doc1"
                    self.closed = False
                    self.close_args = inner.close_args
                    self.saved_reads = 0
                    self.name_reads = 0
                    self.inspected_clean = False

                @property
                def Saved(self):
                    self.saved_reads += 1
                    return self._saved

                @Saved.setter
                def Saved(self, val):
                    self._saved = val
                    self._inner.Saved = val

                @property
                def Name(self):
                    self.name_reads += 1
                    if self.saved_reads >= 1:
                        self.inspected_clean = True
                        self._saved = False
                        self._inner.Saved = False
                    return "Doc1"

                def Close(self, *args, **kwargs):
                    return self._inner.Close(*args, **kwargs)

            wrapped = DirtyAfterSavedInspectDoc(doc)
            interleaved.made = [wrapped]
            launched_interleaved.created = [wrapped]
            launched_interleaved._created_meta = [{"name": "Doc1", "full_name": "Doc1"}]
            launched_interleaved._marshal_app(interleaved)
            launched_interleaved._marshaled_docs = [("direct", wrapped, None)]
            errs = launched_interleaved._emergency_close_com()
            self.assertTrue(wrapped.inspected_clean)
            self.assertTrue(errs)
            self.assertFalse(doc.closed)
            self.assertFalse(interleaved.quit)
            self.assertEqual(launched_interleaved.closed_window_hwnds, [])

            wrapped._saved = True
            doc.Saved = True
            wrapped.saved_reads = 0
            wrapped.name_reads = 0
            wrapped.inspected_clean = False
            with self.assertRaises(cu.Refused):
                launched_interleaved.close()
            self.assertTrue(wrapped.inspected_clean)
            self.assertFalse(doc.closed)
            self.assertFalse(interleaved.quit)
            self.assertEqual(launched_interleaved.closed_window_hwnds, [])

        # If a foreign presentation is opened or the owned presentation becomes dirty in PowerPoint during
        # _release_marshaled_app, or during the final Saved/property verification itself, or if PowerPoint's
        # Presentations collection cannot be enumerated, cleanup refuses without closing any window or calling Quit().
        ppt_late_dirty = FakeApp(count=0)
        launched_late_dirty = self.launched(ppt_late_dirty, key="powerpoint")
        orig_dirty_release = launched_late_dirty._release_marshaled_app

        def _dirty_on_release():
            orig_dirty_release()
            ppt_late_dirty.made[0].Saved = False

        launched_late_dirty._release_marshaled_app = _dirty_on_release
        with self.assertRaises(cu.Refused):
            launched_late_dirty.close()
        self.assertFalse(ppt_late_dirty.made[0].closed)
        self.assertFalse(ppt_late_dirty.quit)
        self.assertEqual(launched_late_dirty.closed_window_hwnds, [])

        ppt_late_foreign = FakeApp(count=0)
        launched_late_foreign = self.launched(ppt_late_foreign, key="powerpoint")
        orig_release = launched_late_foreign._release_marshaled_app

        def _open_foreign_on_release():
            orig_release()
            ppt_late_foreign.Presentations.Add()

        launched_late_foreign._release_marshaled_app = _open_foreign_on_release
        with self.assertRaises(cu.Refused):
            launched_late_foreign.close()
        self.assertFalse(ppt_late_foreign.quit)
        self.assertEqual(launched_late_foreign.closed_window_hwnds, [])

        # Injecting a foreign saved presentation DURING the final Saved read in close() or _emergency_close_com()
        # is detected by the post-property-read collection re-check and refuses without closing any window or quitting.
        for inject_at_saved_read in (4, 8):
            ppt_saved_race = FakeApp(count=0)
            launched_saved_race = self.launched(ppt_saved_race, key="powerpoint")
            base_doc = ppt_saved_race.made[0]

            class ForeignDuringSavedReadDoc:
                def __init__(self, inner, app_ref, trigger_read):
                    self._inner = inner
                    self._app = app_ref
                    self._trigger = trigger_read
                    self.Path = ""
                    self.FullName = "Presentation1"
                    self.Name = "Presentation1"
                    self.closed = False
                    self.close_args = inner.close_args
                    self.saved_reads = 0
                    self.injected = False

                @property
                def Saved(self):
                    self.saved_reads += 1
                    if self.saved_reads >= self._trigger and not self.injected:
                        self.injected = True
                        foreign = self._app.Presentations.Add()
                        foreign.Saved = -1
                        foreign.Name = "ForeignSaved"
                        foreign.FullName = "C:\\Work\\ForeignSaved.pptx"
                        foreign.Path = "C:\\Work"
                    return -1

                def Close(self, *args, **kwargs):
                    return self._inner.Close(*args, **kwargs)

            race_doc = ForeignDuringSavedReadDoc(base_doc, ppt_saved_race, inject_at_saved_read)
            ppt_saved_race.made = [race_doc]
            launched_saved_race.created = [race_doc]
            launched_saved_race._created_meta = [{"name": "Presentation1", "full_name": "Presentation1"}]
            launched_saved_race._marshal_app(ppt_saved_race)
            launched_saved_race._marshaled_docs = [("direct", race_doc, None)]
            if inject_at_saved_read == 4:
                race_errs = launched_saved_race._emergency_close_com()
                self.assertTrue(race_doc.injected)
                self.assertTrue(race_errs)
                self.assertFalse(ppt_saved_race.quit)
                self.assertEqual(launched_saved_race.closed_window_hwnds, [])
            else:
                with self.assertRaises(cu.Refused):
                    launched_saved_race.close()
                self.assertTrue(race_doc.injected)
                self.assertFalse(ppt_saved_race.quit)
                self.assertEqual(launched_saved_race.closed_window_hwnds, [])

        ppt_unenumerable = FakeApp(count=0)
        launched_unenumerable = self.launched(ppt_unenumerable, key="powerpoint")

        class UnenumerablePresCol:
            Count = 1

            def Item(self, _i):
                raise OSError("RPC enumeration failed")

            def __iter__(self):
                raise OSError("RPC iteration failed")

        ppt_unenumerable.Presentations = UnenumerablePresCol()
        with self.assertRaises(cu.Refused):
            launched_unenumerable.close()
        self.assertFalse(ppt_unenumerable.quit)
        self.assertEqual(launched_unenumerable.closed_window_hwnds, [])

    def test_core_tabs_come_from_the_baseline(self):
        self.assertIn("TabHome", cu.baseline_core_tabs("word"))

    def test_outlook_is_never_started(self):
        with self.assertRaises(cu.Unsafe):
            cu.Launched("outlook")

    def test_a_running_single_instance_app_is_refused(self):
        real = cu.Launched.running
        cu.Launched.running = staticmethod(lambda exe: True)
        try:
            with self.assertRaises(cu.Unsafe):
                cu.Launched("powerpoint", dispatch=lambda progid: self.fail("dispatched into the operator's app"))
        finally:
            cu.Launched.running = real

    def test_an_existing_file_needs_merge_and_unsafe_launch_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ribbon.json"
            out.write_text("[]", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cu.main(["--app", "word", "--tab", "Home", "--out", str(out)]), 1)

                def unsafe(app):
                    raise cu.Unsafe("running")

                self.assertEqual(cu.main(["--app", "powerpoint", "--tab", "Home", "--out", str(Path(tmp) / "p.json")],
                                         launcher=unsafe), 2)
            self.assertEqual(out.read_text(encoding="utf-8"), "[]")



class Writes(unittest.TestCase):
    def test_a_missing_app_exits_2_naming_its_process(self):
        def missing(app):
            raise OSError("Invalid class string")

        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(err):
            code = cu.main(["--app", "visio", "--tab", "Home", "--out", str(Path(tmp) / "v.json")], launcher=missing)
        self.assertEqual(code, 2)
        self.assertIn("VISIO.EXE could not be started", err.getvalue())

    def test_a_leftover_backup_name_never_replaces_the_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ribbon.json"
            path.write_text("original", encoding="utf-8")
            for stale in (Path(tmp) / "ribbon.json.1.old",):
                stale.write_text("stale", encoding="utf-8")

            def link_fails(src, dst):
                raise OSError("link refused")

            with self.assertRaises(OSError):
                cu.publish({path: "new"}, link=link_fails)
            self.assertEqual(path.read_text(encoding="utf-8"), "original")

    def test_the_destination_never_goes_missing_during_a_replace(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ribbon.json"
            path.write_text("[]" + chr(10), encoding="utf-8")
            seen = []

            def watching_rename(src, dst):
                seen.append(path.exists())
                os.replace(src, dst)
                seen.append(path.exists())

            cu.publish({path: cu.render([{"id": "word.home"}])}, rename=watching_rename)
            self.assertEqual(seen, [True, True])
            self.assertIn("word.home", path.read_text(encoding="utf-8"))
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["ribbon.json"])

    def test_an_interrupted_write_leaves_the_previous_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ribbon.json"
            path.write_text("[]\n", encoding="utf-8")

            def killed(target, data):
                target.write_bytes(data[:5])
                raise KeyboardInterrupt  # the process stops mid-write

            with self.assertRaises(KeyboardInterrupt):
                cu.publish({path: cu.render([{"id": "word.home"}])}, write=killed)
            self.assertEqual(path.read_text(encoding="utf-8"), "[]\n")
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["ribbon.json"])

    def test_transacted_replace_enlists_before_reading_and_rolls_back_on_mismatch(self):
        events = []

        class FakeKtm:
            def CreateTransaction(self, *args):
                events.append("CreateTransaction")
                return 101

            def CommitTransaction(self, tx):
                events.append(("CommitTransaction", tx))
                return 1

            def RollbackTransaction(self, tx):
                events.append(("RollbackTransaction", tx))
                return 1

        class FakeKernel:
            def CreateFileTransactedW(self, dst, access, share, sec, disp, flags, tpl, tx, mv, ext):
                events.append(("CreateFileTransactedW", dst, access, share, tx))
                return 202

            def CreateHardLinkTransactedW(self, backup, dst, sec, tx):
                events.append(("CreateHardLinkTransactedW", backup, dst, tx))
                return 1

            def MoveFileTransactedW(self, src, dst, prog, data, flags, tx):
                events.append(("MoveFileTransactedW", src, dst, flags, tx))
                return 1

            def DeleteFileTransactedW(self, dst, tx):
                events.append(("DeleteFileTransactedW", dst, tx))
                return 1

            def CloseHandle(self, h):
                events.append(("CloseHandle", h))
                return 1

        cu.transacted_replace(
            Path("staged.new"), Path("out.json"), Path("out.old"), b"expected",
            on_enlisted=lambda d: events.append(("on_enlisted", str(d))),
            ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: (events.append(("open_osf", h)) or 303),
            fdopen=lambda fd, mode: io.BytesIO(b"expected"),
        )
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("open_osf", 202),
            ("on_enlisted", "out.json"),
            ("CreateHardLinkTransactedW", "out.old", "out.json", 101),
            ("MoveFileTransactedW", "staged.new", "out.json", 1, 101),
            ("CommitTransaction", 101),
            ("CloseHandle", 101),
        ])
        events.clear()
        with self.assertRaises(cu.Refused):
            cu.transacted_replace(
                Path("staged.new"), Path("out.json"), Path("out.old"), b"expected",
                ktmw32=FakeKtm(), kernel32=FakeKernel(),
                open_osf=lambda h, mode: 303,
                fdopen=lambda fd, mode: io.BytesIO(b"modified_by_editor"),
            )
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("RollbackTransaction", 101),
            ("CloseHandle", 101),
        ])
        # Transacted rollback unlink and restore also enlist in KTM before comparing and roll back on mismatch.
        events.clear()
        self.assertTrue(cu.transacted_unlink(
            Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"expected"),
        ))
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("DeleteFileTransactedW", "out.json", 101),
            ("CommitTransaction", 101),
            ("CloseHandle", 101),
        ])
        events.clear()
        self.assertFalse(cu.transacted_unlink(
            Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"edited_after_place"),
        ))
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("RollbackTransaction", 101),
            ("CloseHandle", 101),
        ])
        events.clear()
        self.assertTrue(cu.transacted_restore(
            Path("out.old"), Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"expected"),
        ))
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("MoveFileTransactedW", "out.old", "out.json", 1, 101),
            ("CommitTransaction", 101),
            ("CloseHandle", 101),
        ])
        events.clear()
        self.assertFalse(cu.transacted_restore(
            Path("out.old"), Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"edited_after_place"),
        ))
        self.assertEqual(events, [
            "CreateTransaction",
            ("CreateFileTransactedW", "out.json", 0x80000000 | 0x00010000, 1, 101),
            ("RollbackTransaction", 101),
            ("CloseHandle", 101),
        ])

        # If restoration fails transiently (for example a sharing violation on CreateFileTransactedW),
        # the backup is preserved rather than deleted, whereas if dst was superseded by a concurrent save,
        # the backup is unlinked.
        unlinked = []

        class FakeBackupPath:
            def __init__(self, name="out.old"):
                self.name = name

            def __str__(self):
                return self.name

            def exists(self):
                return True

            def unlink(self):
                unlinked.append(self.name)

        class SharingViolationKernel(FakeKernel):
            def CreateFileTransactedW(self, dst, access, share, sec, disp, flags, tpl, tx, mv, ext):
                import ctypes
                ctypes.set_last_error(32)  # ERROR_SHARING_VIOLATION
                events.append(("CreateFileTransactedW_locked", dst))
                return 0

        events.clear()
        self.assertFalse(cu.transacted_restore(
            FakeBackupPath(), Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=SharingViolationKernel(),
        ))
        self.assertEqual(unlinked, [])
        self.assertFalse(cu.transacted_restore(
            FakeBackupPath(), Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"edited_after_place"),
        ))
        self.assertEqual(unlinked, ["out.old"])
        unlink_status = []
        self.assertFalse(cu.transacted_unlink(
            Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=SharingViolationKernel(),
            status_out=unlink_status,
        ))
        self.assertEqual(unlink_status, ["failed"])
        unlink_status.clear()
        self.assertFalse(cu.transacted_unlink(
            Path("out.json"), b"expected", ktmw32=FakeKtm(), kernel32=FakeKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"edited_after_place"),
            status_out=unlink_status,
        ))
        self.assertEqual(unlink_status, ["superseded"])

        # Non-TxF volumes (WinError 6832) hold h_lock open via CreateFileW across verification, on_enlisted,
        # CreateHardLinkW, and SetFileInformationByHandle before closing h_lock.
        class NoTxfKernel(FakeKernel):
            def CreateFileTransactedW(self, dst, access, share, sec, disp, flags, tpl, tx, mv, ext):
                import ctypes
                ctypes.set_last_error(6832)
                events.append(("CreateFileTransactedW_no_txf", dst))
                return 0

            def CreateMutexW(self, sec, initial, name):
                events.append("CreateMutexW")
                return 401

            def WaitForSingleObject(self, h, ms):
                events.append(("WaitForSingleObject", h))
                return 0

            def ReleaseMutex(self, h):
                events.append(("ReleaseMutex", h))
                return 1

            def CreateFileW(self, path, access, share, sec, disp, flags, tpl):
                h = 502 if str(path).endswith("staged.new") or str(path).endswith("out.old") else 501
                events.append(("CreateFileW", str(path), access, share, h))
                return h

            def CreateHardLinkW(self, backup, dst, sec):
                events.append(("CreateHardLinkW", backup, dst))
                return 1

            def SetFileInformationByHandle(self, h, info_class, buf, size):
                import ctypes
                raw = ctypes.string_at(buf, size) if info_class == 22 else b""
                events.append(("SetFileInformationByHandle", h, info_class, raw))
                return 1

        events.clear()
        unicode_dst = Path("capture-\U0001f4c4.json")
        cu.transacted_replace(
            Path("staged.new"), unicode_dst, Path("out.old"), b"expected",
            on_enlisted=lambda d: events.append(("on_enlisted", str(d))),
            ktmw32=FakeKtm(), kernel32=NoTxfKernel(),
            open_osf=lambda h, mode: (events.append(("open_osf", h)) or 303),
            fdopen=lambda fd, mode: io.BytesIO(b"expected"),
        )
        rename_idx, rename_raw = next(
            (idx, e[3]) for idx, e in enumerate(events)
            if isinstance(e, tuple) and e[:3] == ("SetFileInformationByHandle", 502, 22)
        )
        # h_lock (501) is opened with FILE_SHARE_READ | FILE_SHARE_DELETE (1 | 4, excluding FILE_SHARE_WRITE)
        # and closed only AFTER SetFileInformationByHandle(502, 22), and supplementary Unicode
        # characters in the destination path encode their full UTF-16LE byte length without truncating the tail.
        self.assertIn(("CreateFileW", str(unicode_dst), 0x80000000, 1 | 4, 501), events)
        self.assertLess(rename_idx, events.index(("CloseHandle", 501)))
        import ctypes as _ct, os as _os
        len_off = _ct.sizeof(_ct.c_void_p) * 2
        fn_len = int.from_bytes(rename_raw[len_off:len_off + 4], "little")
        decoded_dst = rename_raw[len_off + 4:len_off + 4 + fn_len].decode("utf-16-le")
        self.assertEqual(decoded_dst, _os.path.abspath(str(unicode_dst)))
        events.clear()
        self.assertTrue(cu.transacted_unlink(
            Path("out.json"), b"expected",
            on_enlisted=lambda d: events.append(("on_enlisted", str(d))),
            ktmw32=FakeKtm(), kernel32=NoTxfKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"expected"),
        ))
        self.assertIn(("CreateFileW", "out.json", 0x80000000 | 0x00010000, 1, 501), events)
        self.assertLess(
            events.index(("SetFileInformationByHandle", 501, 13, b"")),
            events.index(("CloseHandle", 501)),
        )
        events.clear()
        self.assertFalse(cu.transacted_unlink(
            Path("out.json"), b"expected",
            ktmw32=FakeKtm(), kernel32=NoTxfKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"modified"),
            status_out=unlink_status,
        ))
        self.assertNotIn(("SetFileInformationByHandle", 501, 13, b""), events)
        events.clear()
        unlinked.clear()
        self.assertFalse(cu.transacted_restore(
            FakeBackupPath(), Path("out.json"), b"expected",
            ktmw32=FakeKtm(), kernel32=NoTxfKernel(),
            open_osf=lambda h, mode: 303, fdopen=lambda fd, mode: io.BytesIO(b"modified"),
        ))
        self.assertIn(("CreateFileW", "out.json", 0x80000000, 1 | 4, 501), events)
        self.assertEqual(unlinked, ["out.old"])
        self.assertFalse(any(isinstance(e, tuple) and e[0] == "SetFileInformationByHandle" for e in events))

        # If unlinking the staged temporary file fails after link() creates a create_only destination,
        # the destination is already registered in placed and rolled back via transacted_unlink.
        import unittest.mock as _mock
        rolled_back = []
        with _mock.patch("tempfile.mkstemp", side_effect=[(11, "main.json.1.new"), (12, "side.json.2.new")]), \
             _mock.patch("os.close"), \
             _mock.patch.object(Path, "mkdir"), \
             _mock.patch.object(Path, "read_bytes", side_effect=[b"main", b"side"]), \
             _mock.patch.object(Path, "exists", return_value=True), \
             _mock.patch.object(Path, "unlink", side_effect=[PermissionError("scanner lock"), None]), \
             _mock.patch("office_com.transacted_unlink", side_effect=lambda p, b, status_out=None: (rolled_back.append((str(p), b)) or True)):
            with self.assertRaises(PermissionError):
                cu.publish(
                    {Path("main.json"): "main", Path("side.json"): "side"},
                    write=lambda p, d: None,
                    link=lambda s, d: None,
                    create_only={Path("main.json"), Path("side.json")},
                )
        self.assertEqual(rolled_back, [("main.json", b"main")])

        # If unlinking a backup (.old) fails after all destinations have been replaced, publish()
        # preserves the committed outcome (does not raise or roll back), attempts cleanup of every
        # remaining backup, and reports the retained backup path on stderr.
        unlinked_backups = []

        def unlink_fails_on_first_old(self_path):
            name = str(self_path)
            unlinked_backups.append(name)
            if name.startswith("main.json.") and name.endswith(".old"):
                raise PermissionError("scanner holds backup")

        err_cleanup = io.StringIO()
        with _mock.patch("tempfile.mkstemp", side_effect=[(11, "main.json.1.new"), (12, "side.json.2.new")]), \
             _mock.patch("os.close"), \
             _mock.patch.object(Path, "mkdir"), \
             _mock.patch.object(Path, "read_bytes", side_effect=[b"main", b"side"]), \
             _mock.patch.object(Path, "is_file", return_value=True), \
             _mock.patch.object(Path, "exists", return_value=True), \
             _mock.patch.object(Path, "unlink", autospec=True, side_effect=unlink_fails_on_first_old), \
             contextlib.redirect_stderr(err_cleanup):
            cu.publish(
                {Path("main.json"): "main", Path("side.json"): "side"},
                write=lambda p, d: None,
                link=lambda s, d: None,
                rename=lambda s, d: None,
            )
        self.assertEqual(len(unlinked_backups), 2)
        self.assertIn("publish: backup cleanup could not remove main.json.", err_cleanup.getvalue())


class Round3(unittest.TestCase):
    def test_each_apps_build_is_read_in_its_own_form(self):
        word = type("W", (), {"Build": "16.0.20625", "Version": "16.0"})()
        excel = type("X", (), {"Build": 20625, "Version": "16.0"})()
        self.assertEqual((cu.reported_build(word), cu.reported_build(excel)), ("16.0.20625", "16.0.20625"))
        excel_com = type("X", (), {"Build": 20625.0, "Version": "16.0"})()  # what Excel really returns through COM
        self.assertEqual(cu.reported_build(excel_com), "16.0.20625")
        self.assertTrue(cu.same_build(cu.reported_build(excel), BUILD))

    def test_a_classic_capture_needs_the_simplified_layout_off(self):
        class T(E):
            def __init__(self, state):
                super().__init__("Button", "Simplified", "SingleLineRibbonToggle")
                self.state = state

            def toggle_state(self):
                return self.state

        self.assertIsNone(cu.layout_problem(E("Window", kids=[T(0)]), "classic"))
        self.assertIn("Simplified layout", cu.layout_problem(E("Window", kids=[T(1)]), "classic"))
        self.assertIsNone(cu.layout_problem(E("Window"), "classic"))
        self.assertIn("no Simplified Ribbon switch", cu.layout_problem(E("Window"), "simplified"))
        self.assertIn("§15", cu.layout_problem(E("Window", kids=[T(0)]), "simplified"))

    def test_a_document_opened_mid_capture_stops_it(self):
        launched = cu.Launched.__new__(cu.Launched)
        launched.exe, launched.created = "POWERPNT.EXE", [object()]
        launched.open_documents = lambda: 2
        with self.assertRaises(cu.Refused):
            launched.check_alone()
        launched.open_documents = lambda: 1
        launched.check_alone()

    def test_geometry_that_moved_is_dropped(self):
        ctx = cu.Context("word", BUILD, IDS, origin=(0, 0))
        a = {"window": (0, 0, 10, 10), "origin": (0, 0), "dpi": 96, "zoomed": True}
        self.assertTrue(cu.same_geometry(a, dict(a)))
        self.assertFalse(cu.same_geometry(a, dict(a, window=(5, 0, 15, 10))))
        ctx.drop_geometry("moved")
        self.assertIsNone(ctx.origin)
        self.assertIn("no bounds: moved", ctx.notes)

    def test_a_merge_keeps_a_disposition_and_a_fresh_record_gains_none(self):
        # D02 T01 §28: a disposition and its reason are written by hand, and a recapture refreshes only what it measures.
        decided = {"disposition": "equivalent", "dispositionReason": "Cloud dictation; Windows speech replaces it."}
        old = [dict({"id": "word.home.voice.dictate", "label": "Dictate", "order": 1, "behaviour": "Starts dictation."},
                    **decided),
               {"id": "word.home.gone", "label": "Gone", "disposition": "excluded", "dispositionReason": "No equivalent."}]
        new = [{"id": "word.home.voice.dictate", "label": "Dictate", "order": 4,
                "bounds": {"x": 1, "y": 2, "width": 3, "height": 4}, "captureProfile": "fhd-100"},
               {"id": "word.home.voice.new", "label": "New", "order": 5}]
        out = {r["id"]: r for r in cu.merge(old, new)}
        dictate = out["word.home.voice.dictate"]
        self.assertEqual({k: dictate.get(k) for k in decided}, decided)
        self.assertEqual((dictate["order"], dictate["bounds"]["x"], dictate["behaviour"]), (4, 1, "Starts dictation."))
        self.assertEqual(out["word.home.gone"]["disposition"], "excluded")  # a record not captured stays, as it is
        self.assertNotIn("disposition", out["word.home.voice.new"])
        self.assertNotIn("dispositionReason", out["word.home.voice.new"])

    def test_split_buttons_without_their_own_id_merge_by_idmso(self):
        old = [{"id": "w.g.x", "parent": "w.g", "idMso": "First", "label": "X", "behaviour": "About First."},
               {"id": "w.g.x-second", "parent": "w.g", "idMso": "Second", "label": "X"}]
        new = [{"id": "w.g.x", "parent": "w.g", "idMso": "Second", "label": "X", "order": 0},
               {"id": "w.g.x-first", "parent": "w.g", "idMso": "First", "label": "X", "order": 1}]
        out = {r["idMso"]: r for r in cu.merge(old, new)}
        self.assertEqual((out["First"].get("behaviour"), out["First"]["order"], len(out)), ("About First.", 1, 2))

    def test_expand_reads_items_from_a_separate_popup_window(self):
        class Drop(E):
            def __init__(self):
                super().__init__("MenuItem", "Select", "SelectMenu")
                self.open = False

            def expand_state(self):
                return 1 if self.open else 0

            def expand(self):
                self.open = True

            def collapse(self):
                self.open = False

        drop = Drop()
        unv_drop = Drop()
        popup = E("Window", "Select", kids=[E("MenuItem", "Select All", "SelectAll"), E("MenuItem", "Selection Pane")])
        ctx = cu.Context("word", BUILD, {"SelectMenu", "SelectAll"})
        rec = ctx.base("word.home.editing.select", "control", "Select", 0, drop, parent="word.home.editing",
                       controlType="menu", idMso="SelectMenu")
        unv_group = ctx.base("word.home.addin", "group", "Addin", 1, E("Group", "Addin"), parent="word.home",
                             baselineMissing=True)
        unv_rec = ctx.base("word.home.addin.menu", "control", "AddinMenu", 0, unv_drop, parent="word.home.addin",
                           controlType="menu", baselineMissing=True)
        ctx.unverified.extend([unv_group, unv_rec])
        launched = type("L", (), {"proc": type("P", (), {"pid": 1})(), "hwnd": 5, "check_alone": lambda self: None})()
        uia = type("U", (), {"element": lambda self, h: popup if h == 77 else E("Window", "Doc")})()
        win = type("W", (), {"popups": lambda self, pid: [77] if (drop.open or unv_drop.open) else []})()
        real, real_sleep = cu.wait_for, cu.time.sleep
        cu.wait_for = lambda test, seconds=0, step=0: test()
        cu.time.sleep = lambda s: None
        try:
            out = cu.expand_all([rec], None, ctx, launched, uia, win, unverified_start=0)
        finally:
            cu.wait_for, cu.time.sleep = real, real_sleep
        self.assertEqual([r["label"] for r in out[1:]], ["Select All", "Selection Pane"])
        self.assertEqual(out[1]["idMso"], "SelectAll")
        self.assertFalse(drop.open)
        self.assertFalse(unv_drop.open)
        self.assertEqual(
            [(r["kind"], r["label"], r.get("parent"), r.get("baselineMissing")) for r in ctx.unverified],
            [
                ("group", "Addin", "word.home", True),
                ("control", "AddinMenu", "word.home.addin", True),
                ("menuItem", "Select All", "word.home.addin.menu", True),
                ("menuItem", "Selection Pane", "word.home.addin.menu", True),
            ],
        )

    def test_expand_checks_ownership_before_each_ui_action(self):
        class Drop(E):
            def __init__(self, stay_open=False):
                super().__init__("MenuItem", "Select", "SelectMenu")
                self.open, self.calls, self.stay_open = False, [], stay_open

            def expand_state(self):
                return 1 if self.open else 0

            def expand(self):
                self.calls.append("expand")
                self.open = True

            def collapse(self):
                self.calls.append("collapse")
                if not self.stay_open:
                    self.open = False

        real_wait, real_sleep = cu.wait_for, cu.time.sleep
        cu.wait_for = lambda test, seconds=0, step=0: test()
        cu.time.sleep = lambda s: None
        try:
            for fail_on, stay_open, expected_calls in (
                (1, False, []),
                (2, False, ["expand"]),
                (3, True, ["expand", "collapse"]),
                (4, True, ["expand", "collapse", "expand"]),
            ):
                drop = Drop(stay_open=stay_open)
                ctx = cu.Context("word", BUILD, {"SelectMenu"})
                rec = ctx.base("word.home.editing.select", "control", "Select", 0, drop, parent="word.home.editing",
                               controlType="menu", idMso="SelectMenu")
                seen = []

                def check(self, limit=fail_on, counter=seen):
                    counter.append(1)
                    if len(counter) >= limit:
                        raise cu.Refused("now holds 2 documents")

                launched = type("L", (), {"proc": type("P", (), {"pid": 1})(), "hwnd": 5, "check_alone": check})()
                uia = type("U", (), {"element": lambda self, h: E("Window", "Doc")})()
                win = type("W", (), {"popups": lambda self, pid, d=drop: [77] if d.open else []})()
                with self.assertRaises(cu.Refused):
                    cu.expand_all([rec], None, ctx, launched, uia, win)
                self.assertEqual(drop.calls, expected_calls)
        finally:
            cu.wait_for, cu.time.sleep = real_wait, real_sleep

    def test_new_controls_in_verified_groups_carry_baseline_missing(self):
        recs, _ = Walk().records()
        by = {r["label"]: r for r in recs}
        self.assertNotIn("baselineMissing", by["Bold"])
        self.assertIs(by["Font"].get("baselineMissing"), True)
        self.assertIsNone(by["Font"].get("idMso"))
        # An empty unverified group on a verified tab is routed to ctx.unverified, not the main inventory.
        ctx = cu.Context("word", BUILD, IDS)
        lower = E("Pane", "Lower Ribbon", kids=[E("Group", "Home", kids=[E("Group", "EmptyAddin")])])
        tab = E("TabItem", "Home", "TabHome")
        main_recs = cu.walk_tab(tab, 0, lower, ctx)
        self.assertEqual([r["kind"] for r in main_recs], ["tab"])
        self.assertEqual([(r["label"], r["kind"], r["baselineMissing"]) for r in ctx.unverified],
                         [("EmptyAddin", "group", True)])
        self.assertIn("EmptyAddin", ctx.skipped[0])

    def test_replacement_document_and_close_reference_release(self):
        import ctypes
        import threading
        import weakref
        caller_tid = threading.get_ident()
        tids, hresults = [], []

        def record_com():
            tids.append(threading.get_ident())
            apt_type = ctypes.c_int(-1)
            apt_qual = ctypes.c_int(-1)
            hresults.append(ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(apt_type), ctypes.byref(apt_qual)))

        app = FakeApp(count=0)
        real_add = app.Presentations.Add
        app.Presentations.Add = lambda: (record_com(), real_add())[1]
        launched = Launch().launched(app)
        launched.check_alone()
        launched._apartment.call(record_com)
        self.assertEqual(hresults, [0, 0])
        self.assertEqual(len(set(tids)), 1)
        self.assertNotEqual(tids[0], caller_tid)
        # Closing the tool's document and opening an operator document keeps Count == 1, but must be refused.
        app.made[0].Close()
        real_add()
        self.assertEqual(launched.open_documents(), 1)
        with self.assertRaises(cu.Refused):
            launched.check_alone()
        with self.assertRaises(cu.Refused):
            launched.close()
        self.assertFalse(app.quit)
        launched._apartment.close()
        # Verify loop reference is released before proc.exited() waits.
        q_launched = Launch().launched(FakeApp(count=0))
        doc_ref = weakref.ref(q_launched.created[0])
        alive_during_wait = []
        q_launched.proc.exited = lambda seconds: (alive_during_wait.append(doc_ref() is not None) or True)
        q_launched.close()
        self.assertEqual(alive_during_wait, [False])
        # Verify blocked COM initialization is bounded by init_timeout and cleans up the apartment and instance.
        import time
        unblock = threading.Event()
        late_app = FakeApp(0)
        created_apt = []
        orig_apt_init = cu._Apartment.__init__

        def track_apt(apt_self, *args, **kwargs):
            orig_apt_init(apt_self, *args, **kwargs)
            created_apt.append(apt_self)

        cu._Apartment.__init__ = track_apt
        try:
            t0 = time.monotonic()
            with self.assertRaises(cu.Refused) as err:
                cu.Launched("word", dispatch=lambda p: (unblock.wait(2.0), late_app)[1], init_timeout=0.05)
            elapsed = time.monotonic() - t0
            unblock.set()
            created_apt[-1]._thread.join(timeout=1.0)
            self.assertFalse(created_apt[-1]._thread.is_alive())
            self.assertLess(elapsed, 1.0)
            self.assertIn("did not finish starting", str(err.exception))
            self.assertEqual(len(late_app.made), 0)
            self.assertTrue(late_app.quit)
            # Also verify if Documents.Add() blocks past init_timeout, the late document is closed and app quits.
            unblock_add = threading.Event()
            late_doc_app = FakeApp(0)
            orig_doc_add = late_doc_app.Documents.Add
            late_doc_app.Documents.Add = lambda: (unblock_add.wait(2.0), orig_doc_add())[1]
            with self.assertRaises(cu.Refused):
                cu.Launched("word", dispatch=lambda p: late_doc_app, init_timeout=0.05)
            unblock_add.set()
            created_apt[-1]._thread.join(timeout=1.0)
            self.assertFalse(created_apt[-1]._thread.is_alive())
            self.assertEqual(len(late_doc_app.made), 1)
            self.assertTrue(late_doc_app.made[0].closed)
            self.assertTrue(late_doc_app.quit)
        finally:
            cu._Apartment.__init__ = orig_apt_init
        # Verify in a real child subprocess that exits immediately after cu.main() returns 2 on launch timeout:
        # 1) When Documents.Add() outlasts both init_timeout and _recover_hung_launch's initial join (e.g. 0.9s delay
        #    with init_timeout=0.05, so doc_closed and quit are still False when main() returns 2), _Apartment's
        #    bounded atexit hook waits for the delayed Documents.Add() to finish and runs cleanup before exit.
        import subprocess
        import sys
        probe_delayed = (
            "import atexit, ctypes, importlib.util, json, sys, threading, time\n"
            f"spec = importlib.util.spec_from_file_location('cu', {str(SCRIPTS / 'capture-ui.py')!r})\n"
            "cu = importlib.util.module_from_spec(spec); spec.loader.exec_module(cu)\n"
            "state = {'doc_closed': False, 'quit': False}\n"
            "def require_com(owner_tid):\n"
            "    at, aq = ctypes.c_int(-1), ctypes.c_int(-1)\n"
            "    if ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(at), ctypes.byref(aq)) != 0:\n"
            "        raise RuntimeError('COM not initialized on thread')\n"
            "    if threading.get_ident() != owner_tid:\n"
            "        raise RuntimeError('proxy called on wrong apartment thread')\n"
            "class Doc:\n"
            "    Name = 'Doc1'; FullName = 'Doc1'\n"
            "    def __init__(self, tid): self._owner_tid = tid\n"
            "    def Close(self):\n"
            "        require_com(self._owner_tid)\n"
            "        state['doc_closed'] = True; Docs.Count = 0\n"
            "class Docs:\n"
            "    Count = 0\n"
            "    def __init__(self, tid): self._owner_tid = tid\n"
            "    def Add(self):\n"
            "        require_com(self._owner_tid)\n"
            "        time.sleep(0.9); Docs.Count = 1; return Doc(self._owner_tid)\n"
            "    def __iter__(self): return iter([])\n"
            "class App:\n"
            "    Visible = False\n"
            "    def __init__(self):\n"
            "        self._owner_tid = threading.get_ident()\n"
            "        require_com(self._owner_tid)\n"
            "        self.Documents = Docs(self._owner_tid)\n"
            "    def Quit(self):\n"
            "        require_com(self._owner_tid)\n"
            "        state['quit'] = True\n"
            "atexit.register(lambda: print('ATEXIT:' + json.dumps(state), flush=True))\n"
            "rc = cu.main(['--app', 'word', '--tab', 'Home', '--merge', '--out', 'nonexistent_out.json'],\n"
            "             launcher=lambda app: cu.Launched(app, dispatch=lambda p: App(), init_timeout=0.05))\n"
            "print('AT_MAIN_RETURN:' + json.dumps(state), flush=True)\n"
            "print('MAIN_RC:' + str(rc), flush=True)\n"
            "sys.exit(rc)\n"
        )
        proc = subprocess.run([sys.executable, "-c", probe_delayed], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("MAIN_RC:2", proc.stdout)
        self.assertIn('AT_MAIN_RETURN:{"doc_closed": false, "quit": false}', proc.stdout)
        self.assertIn('ATEXIT:{"doc_closed": true, "quit": true}', proc.stdout)
        # 2) When an owned instance's post-Add window lookup blocks beyond the atexit shutdown budget (waits on an
        #    unset Event forever), ownership (hwnd, proc, and marshaled created document) is bound before the hang,
        #    and _abandon_hung_launch marshals the COM proxies onto a COM-initialized emergency apartment, closes
        #    only the owned document, calls App.Quit(), verifies proc.exited(), and closes proc before exit.
        probe_hung_add = (
            "import atexit, ctypes, importlib.util, json, sys, threading\n"
            f"spec = importlib.util.spec_from_file_location('cu', {str(SCRIPTS / 'capture-ui.py')!r})\n"
            "cu = importlib.util.module_from_spec(spec); spec.loader.exec_module(cu)\n"
            "cu.Win = lambda: type('W', (), {'top': lambda self, h: h})()\n"
            "never = threading.Event()\n"
            "state = {\n"
            "    'bound_before_add': False, 'marshaled_on_sta': False, 'unmarshaled_on_new_sta': False,\n"
            "    'doc_closed': False, 'quit': False, 'exited_checked': False, 'proc_closed': False,\n"
            "}\n"
            "def require_com(owner_tid):\n"
            "    at, aq = ctypes.c_int(-1), ctypes.c_int(-1)\n"
            "    if ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(at), ctypes.byref(aq)) != 0:\n"
            "        raise RuntimeError('COM not initialized on thread')\n"
            "    if threading.get_ident() != owner_tid:\n"
            "        raise RuntimeError('proxy called on wrong apartment thread')\n"
            "class Proc:\n"
            "    pid = 77\n"
            "    def exited(self, s):\n"
            "        state['exited_checked'] = bool(state['doc_closed'] and state['quit'])\n"
            "        return state['exited_checked']\n"
            "    def close(self): state['proc_closed'] = bool(state['exited_checked'])\n"
            "shared_docs = []\n"
            "class Doc:\n"
            "    Name = 'Doc1'; FullName = 'Doc1'; Saved = -1; closed = False\n"
            "    def __init__(self, tid, tok='doc-1'): self._owner_tid = tid; self._doc_token = tok\n"
            "    def __com_marshal__(self):\n"
            "        require_com(self._owner_tid)\n"
            "        tok = self._doc_token\n"
            "        return lambda: Doc(threading.get_ident(), tok)\n"
            "    def Close(self):\n"
            "        require_com(self._owner_tid)\n"
            "        self.closed = True; state['doc_closed'] = True; shared_docs.clear()\n"
            "class Docs:\n"
            "    def __init__(self, tid): self._owner_tid = tid\n"
            "    @property\n"
            "    def Count(self):\n"
            "        require_com(self._owner_tid)\n"
            "        return len(shared_docs)\n"
            "    def Add(self):\n"
            "        require_com(self._owner_tid)\n"
            "        shared_docs.append(Doc(self._owner_tid))\n"
            "        return shared_docs[-1]\n"
            "    def Item(self, i):\n"
            "        require_com(self._owner_tid)\n"
            "        return Doc(self._owner_tid, shared_docs[0]._doc_token)\n"
            "    def __iter__(self):\n"
            "        require_com(self._owner_tid)\n"
            "        return iter([Doc(self._owner_tid, d._doc_token) for d in list(shared_docs)])\n"
            "class AW:\n"
            "    @property\n"
            "    def Hwnd(self):\n"
            "        if shared_docs:\n"
            "            never.wait()\n"
            "        return 42\n"
            "class App:\n"
            "    Visible = False\n"
            "    ActiveWindow = AW()\n"
            "    def __init__(self, tid=None):\n"
            "        self._owner_tid = tid or threading.get_ident()\n"
            "        require_com(self._owner_tid)\n"
            "        self.Documents = Docs(self._owner_tid)\n"
            "    def __com_marshal__(self):\n"
            "        require_com(self._owner_tid)\n"
            "        origin_tid = self._owner_tid\n"
            "        state['marshaled_on_sta'] = True\n"
            "        def unmarshal():\n"
            "            new_tid = threading.get_ident()\n"
            "            require_com(new_tid)\n"
            "            if new_tid == origin_tid:\n"
            "                raise RuntimeError('unmarshaled on blocked origin STA')\n"
            "            state['unmarshaled_on_new_sta'] = True\n"
            "            return App(tid=new_tid)\n"
            "        return unmarshal\n"
            "    def Quit(self):\n"
            "        require_com(self._owner_tid)\n"
            "        state['quit'] = True\n"
            "def make_owner(hwnd, exe):\n"
            "    if not shared_docs:\n"
            "        state['bound_before_add'] = True\n"
            "    return Proc()\n"
            "atexit.register(lambda: print('ATEXIT:' + json.dumps(state), flush=True))\n"
            "rc = cu.main(['--app', 'word', '--tab', 'Home', '--merge', '--out', 'nonexistent_out.json'],\n"
            "             launcher=lambda app: cu.Launched(app, dispatch=lambda p: App(), owner=make_owner, init_timeout=0.05))\n"
            "print('AT_MAIN_RETURN:' + json.dumps(state), flush=True)\n"
            "print('MAIN_RETURNED:' + str(rc), flush=True)\n"
            "sys.exit(rc)\n"
        )
        proc_hung_add = subprocess.run([sys.executable, "-c", probe_hung_add], capture_output=True, text=True, timeout=4.5)
        self.assertEqual(proc_hung_add.returncode, 2, proc_hung_add.stderr)
        self.assertIn("MAIN_RETURNED:2", proc_hung_add.stdout)
        self.assertIn(
            'AT_MAIN_RETURN:{"bound_before_add": true, "marshaled_on_sta": true, "unmarshaled_on_new_sta": false, '
            '"doc_closed": false, "quit": false, "exited_checked": false, "proc_closed": false}',
            proc_hung_add.stdout,
        )
        self.assertIn(
            'ATEXIT:{"bound_before_add": true, "marshaled_on_sta": true, "unmarshaled_on_new_sta": true, '
            '"doc_closed": true, "quit": true, "exited_checked": true, "proc_closed": true}',
            proc_hung_add.stdout,
        )
        # 2b) Both normal and emergency cleanup honor PowerPoint's MsoTriState (msoTrue = -1, msoFalse = 0),
        #     refuse to close dirty owned documents (Saved = 0), refuse to close any document when created=[]
        #     (even if a sole blank presentation is open while Add() is pending), preserve unowned documents,
        #     and refuse to quit when foreign/dirty documents remain or document enumeration fails.
        class Pres:
            def __init__(self, name, saved=-1, path=""):
                self.Name, self.FullName = name, name
                self.Path = path
                self.Saved = saved
                self.closed = False

            def Close(self):
                self.closed = True

        own_pres = Pres("Presentation1", saved=-1)  # msoTrue = -1
        foreign_pres = Pres("Presentation2", saved=0)  # msoFalse = 0

        class PresCol:
            def __init__(self, items):
                self.items = items

            @property
            def Count(self):
                return sum(1 for p in self.items if not p.closed)

            def Item(self, i):
                open_items = [p for p in self.items if not p.closed]
                return open_items[i - 1]

        class PptApp:
            def __init__(self, col):
                self.Presentations = col
                self.quit = False

            def Quit(self):
                self.quit = True

        ppt_app = PptApp(PresCol([own_pres, foreign_pres]))
        ppt_launched = cu.Launched.__new__(cu.Launched)
        ppt_launched.key, ppt_launched.exe, ppt_launched.owned = "powerpoint", "POWERPNT.EXE", True
        ppt_launched.app = ppt_app
        ppt_launched.created = [own_pres]
        ppt_launched._created_meta = [cu.Launched._doc_meta(own_pres)]
        ppt_launched.proc = None
        ppt_launched.cleanup_errors = []
        ppt_launched._marshal_app(ppt_app)
        errs = ppt_launched._emergency_close_com()
        self.assertFalse(own_pres.closed)
        self.assertFalse(foreign_pres.closed)
        self.assertEqual(foreign_pres.Saved, 0)
        self.assertFalse(ppt_app.quit)
        self.assertTrue(any("did not create, so it was left running" in e for e in errs), errs)

        # Dirty owned presentation (Saved = 0, msoFalse) is preserved by BOTH emergency and normal cleanup.
        dirty_own = Pres("Presentation1", saved=0)
        dirty_app = PptApp(PresCol([dirty_own]))
        dirty_launched = cu.Launched.__new__(cu.Launched)
        dirty_launched.key, dirty_launched.exe, dirty_launched.owned = "powerpoint", "POWERPNT.EXE", True
        dirty_launched.app = dirty_app
        dirty_launched.created = [dirty_own]
        dirty_launched._created_meta = [cu.Launched._doc_meta(dirty_own)]
        dirty_launched.proc = None
        dirty_launched.cleanup_errors = []
        dirty_launched._marshal_app(dirty_app)
        dirty_errs = dirty_launched._emergency_close_com()
        self.assertFalse(dirty_own.closed)
        self.assertEqual(dirty_own.Saved, 0)
        self.assertFalse(dirty_app.quit)
        self.assertTrue(any("unsaved changes" in e for e in dirty_errs), dirty_errs)
        with self.assertRaises(cu.Refused):
            dirty_launched._close_impl()
        self.assertFalse(dirty_own.closed)
        self.assertEqual(dirty_own.Saved, 0)
        self.assertFalse(dirty_app.quit)

        # Sole open presentation while Add() is pending (created=[]) is never treated as owned (tested for both
        # Saved = 0 and Saved = -1).
        for initial_saved in (0, -1):
            sole_pres = Pres("Presentation1", saved=initial_saved)
            sole_app = PptApp(PresCol([sole_pres]))
            sole_launched = cu.Launched.__new__(cu.Launched)
            sole_launched.key, sole_launched.exe, sole_launched.owned = "powerpoint", "POWERPNT.EXE", True
            sole_launched.app = sole_app
            sole_launched.created = []
            sole_launched._created_meta = []
            sole_launched.proc = None
            sole_launched.cleanup_errors = []
            sole_launched._marshal_app(sole_app)
            sole_errs = sole_launched._emergency_close_com()
            self.assertFalse(sole_pres.closed)
            self.assertEqual(sole_pres.Saved, initial_saved)
            self.assertFalse(sole_app.quit)
            self.assertTrue(any("did not create, so it was left running" in e for e in sole_errs), sole_errs)

        # When document enumeration fails in emergency cleanup, Quit is never called.
        class BrokenCol:
            @property
            def Count(self):
                raise RuntimeError("RPC enumeration failed")

        broken_app = PptApp(BrokenCol())
        broken_launched = cu.Launched.__new__(cu.Launched)
        broken_launched.key, broken_launched.exe, broken_launched.owned = "powerpoint", "POWERPNT.EXE", True
        broken_launched.app = broken_app
        broken_launched.created = [Pres("Presentation1")]
        broken_launched._created_meta = [cu.Launched._doc_meta(broken_launched.created[0])]
        broken_launched._marshal_app(broken_app)
        enum_errs = broken_launched._emergency_close_com()
        self.assertFalse(broken_app.quit)
        self.assertTrue(any("enumerate documents failed" in e for e in enum_errs), enum_errs)

        # 2c) When emergency cleanup closes the owned blank document, calls Quit, and the process still does not exit,
        #     _abandon_hung_launch reports the failure to stderr instead of swallowing it silently.
        probe_hung_fail = (
            "import ctypes, importlib.util, sys, threading\n"
            f"spec = importlib.util.spec_from_file_location('cu', {str(SCRIPTS / 'capture-ui.py')!r})\n"
            "cu = importlib.util.module_from_spec(spec); spec.loader.exec_module(cu)\n"
            "cu.Win = lambda: type('W', (), {'top': lambda self, h: h})()\n"
            "never = threading.Event()\n"
            "class Proc:\n"
            "    pid = 88\n"
            "    def exited(self, s): return False\n"
            "    def close(self): pass\n"
            "class Doc:\n"
            "    Name = 'Doc1'; FullName = 'Doc1'; Saved = -1; closed = False; _doc_token = 'doc-fail'\n"
            "    def Close(self): self.closed = True; Docs.items.clear()\n"
            "class Docs:\n"
            "    items = []\n"
            "    @property\n"
            "    def Count(self): return len(self.items)\n"
            "    def Add(self):\n"
            "        self.items.append(Doc())\n"
            "        return self.items[-1]\n"
            "    def __iter__(self): return iter(list(self.items))\n"
            "class AW:\n"
            "    @property\n"
            "    def Hwnd(self):\n"
            "        if Docs.items:\n"
            "            never.wait()\n"
            "        return 42\n"
            "class App:\n"
            "    Visible = False; Documents = Docs()\n"
            "    ActiveWindow = AW()\n"
            "    def Quit(self): pass\n"
            "rc = cu.main(['--app', 'word', '--tab', 'Home', '--merge', '--out', 'nonexistent_out.json'],\n"
            "             launcher=lambda app: cu.Launched(app, dispatch=lambda p: App(), owner=lambda h, e: Proc(), init_timeout=0.05))\n"
            "sys.exit(rc)\n"
        )
        proc_hung_fail = subprocess.run([sys.executable, "-c", probe_hung_fail], capture_output=True, text=True, timeout=4.5)
        self.assertEqual(proc_hung_fail.returncode, 2, proc_hung_fail.stderr)
        self.assertIn("emergency shutdown incomplete", proc_hung_fail.stderr)
        self.assertIn("the WINWORD.EXE instance this tool started did not exit", proc_hung_fail.stderr)
        # 3) When dispatch itself is permanently hung before ownership is established, the CLI exits promptly with code 2.
        probe_hung = (
            "import importlib.util, sys, threading\n"
            f"spec = importlib.util.spec_from_file_location('cu', {str(SCRIPTS / 'capture-ui.py')!r})\n"
            "cu = importlib.util.module_from_spec(spec); spec.loader.exec_module(cu)\n"
            "never = threading.Event()\n"
            "rc = cu.main(['--app', 'word', '--tab', 'Home', '--merge', '--out', 'nonexistent_out.json'],\n"
            "             launcher=lambda app: cu.Launched(app, dispatch=lambda p: never.wait(), init_timeout=0.05))\n"
            "print('MAIN_RETURNED:' + str(rc), flush=True)\n"
            "sys.exit(rc)\n"
        )
        proc_hung = subprocess.run([sys.executable, "-c", probe_hung], capture_output=True, text=True, timeout=3.5)
        self.assertEqual(proc_hung.returncode, 2, proc_hung.stderr)
        self.assertIn("MAIN_RETURNED:2", proc_hung.stdout)


class Worker(unittest.TestCase):
    def test_the_parent_answers_ownership_checks_until_the_outcome(self):
        replies, checks = [], []
        launched = type("L", (), {"check_alone": lambda self: checks.append(1)})()
        lines = [json.dumps({"ask": "check_alone"}), json.dumps({"ask": "check_alone"}),
                 json.dumps({"result": {"records": []}}), json.dumps({"never": "read"})]
        outcome = cu.converse(iter(lines), replies.append, launched)
        self.assertEqual((outcome, replies, len(checks)), ({"result": {"records": []}}, ["ok", "ok"], 2))

    def test_a_failed_check_is_answered_with_its_reason(self):
        def refuse(self):
            raise cu.Refused("now holds 2 documents")

        replies = []
        cu.converse(iter([json.dumps({"ask": "check_alone"}), json.dumps({"refused": "x"})]), replies.append,
                    type("L", (), {"check_alone": refuse})())
        self.assertEqual(replies, ["now holds 2 documents"])
        proxy = cu.Proxy({"hwnd": 1, "pid": 2, "build": "16.0.20625", "language": 1033}, lambda q: "now holds 2")
        with self.assertRaises(cu.Refused):
            proxy.check_alone()
        self.assertEqual((proxy.language(), cu.reported_build(proxy.app)), (1033, "16.0.20625"))

    def test_a_worker_that_ends_silently_is_a_refusal(self):
        self.assertIn("refused", cu.converse(iter([]), lambda r: None, None))

    def test_capture_in_worker_enforces_timeout_and_roundtrips_results(self):
        import argparse
        import ctypes
        import sys
        import time
        args = argparse.Namespace(app="word", tab="Home", all_tabs=False, expand=False, layout="classic",
                                  merge=False, out=None)
        checks = []

        def check_with_com(self):
            apt_type = ctypes.c_int(-1)
            apt_qual = ctypes.c_int(-1)
            hr = ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(apt_type), ctypes.byref(apt_qual))
            checks.append(hr)

        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                  "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                  "language": lambda self: 1033, "check_alone": check_with_com})()
        t0 = time.monotonic()
        with self.assertRaises(cu.Refused) as ctx_err:
            cu.capture_in_worker(args, launched, timeout=0.15,
                                 worker_cmd=[sys.executable, "-c", "import time; time.sleep(5)"])
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertIn("timed out", str(ctx_err.exception))
        script = (
            "import json, sys\n"
            "spec = json.loads(sys.stdin.readline())\n"
            "print(json.dumps({'ask': 'check_alone'}), flush=True)\n"
            "ans = json.loads(sys.stdin.readline())['answer']\n"
            "assert ans == 'ok'\n"
            "print(json.dumps({'result': {'records': [{'id': 'word.home'}], 'problems': [], "
            "'skipped': ['s'], 'notes': ['n'], 'unverified': [{'id': 'word.u'}]}}), flush=True)\n"
        )
        recs, problems, ctx = cu.capture_in_worker(args, launched, timeout=5.0,
                                                   worker_cmd=[sys.executable, "-c", script])
        self.assertEqual((recs, problems, ctx.skipped, ctx.notes, ctx.unverified, checks),
                         ([{"id": "word.home"}], [], ["s"], ["n"], [{"id": "word.u"}], [0]))
        # A parent-side ownership check that hangs is also bounded by the worker deadline.
        slow_launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                       "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                       "language": lambda self: 1033,
                                       "check_alone": lambda self: time.sleep(1.5)})()
        t1 = time.monotonic()
        with self.assertRaises(cu.Refused) as slow_err:
            cu.capture_in_worker(args, slow_launched, timeout=0.2,
                                 worker_cmd=[sys.executable, "-c", script])
        self.assertLess(time.monotonic() - t1, 1.0)
        self.assertIn("timed out", str(slow_err.exception))


class CaptureIntegration(unittest.TestCase):
    def _window_tree(self, extra_kids=()):
        tab, lower = home()
        tab.select = lambda: None
        lower.rect = (0, 80, 1920, 200)
        tabs_bar = E("Tab", "Ribbon Tabs", kids=[tab])
        return E("Window", "Document1 - Word", kids=[tabs_bar, lower, *extra_kids])

    def test_capture_refuses_licensing_or_activation_notice(self):
        import argparse
        args = argparse.Namespace(app="word", tab="Home", all_tabs=False, expand=False, layout="classic",
                                  merge=False, out=None)
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                  "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                  "language": lambda self: 1033, "check_alone": lambda self: None})()
        win = type("W", (), {"monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
                             "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1)})()
        root = self._window_tree(extra_kids=[E("Pane", "Unlicensed Product - Most features are disabled")])
        uia = type("U", (), {"element": lambda self, h: root})()
        real_ib, real_sleep = cu.installed_build, cu.time.sleep
        cu.installed_build = lambda: BUILD
        cu.time.sleep = lambda s: None
        try:
            with self.assertRaises(cu.Refused) as err:
                cu.capture(args, launched, uia, win)
            self.assertIn("licence or activation notice", str(err.exception))
            # A licence notice that appears only after the initial scan (e.g. during tab selection) is also refused.
            delayed_root = self._window_tree()
            tabs_bar = next(c for c in delayed_root.kids if c.name == "Ribbon Tabs")
            home_tab = tabs_bar.kids[0]
            home_tab.select = lambda: delayed_root.kids.append(
                E("Pane", "Product Activation Failed - Reduced functionality")
            )
            delayed_uia = type("U", (), {"element": lambda self, h: delayed_root})()
            with self.assertRaises(cu.Refused) as err_delayed:
                cu.capture(args, launched, delayed_uia, win)
            self.assertIn("licence or activation notice", str(err_delayed.exception))
        finally:
            cu.installed_build, cu.time.sleep = real_ib, real_sleep

    def test_geometry_invalidation_strips_sidecar_bounds_and_reports_no_bounds(self):
        root = self._window_tree()
        states = [
            dict(Profile.GOOD, origin=(0, 0), monitor=1),
            dict(Profile.GOOD, origin=(0, 0), monitor=1),
            dict(Profile.GOOD, window=(10, 10, 1930, 1090), origin=(10, 10), monitor=1),
        ]
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                  "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                  "language": lambda self: 1033, "check_alone": lambda self: None,
                                  "close": lambda self: None})()
        win = type("W", (), {"monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
                             "state": lambda self, h: states.pop(0) if len(states) > 1 else states[0]})()
        uia = type("U", (), {"element": lambda self, h: root})()
        real_ib, real_sleep, real_unv = cu.installed_build, cu.time.sleep, cu.UNVERIFIED
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "home.json"
            cu.installed_build = lambda: BUILD
            cu.time.sleep = lambda s: None
            cu.UNVERIFIED = Path(tmp) / "unverified"
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    rc = cu.main(["--app", "word", "--tab", "Home", "--out", str(out_path)],
                                 launcher=lambda app: launched, uia_factory=lambda: uia, win_factory=lambda: win)
            finally:
                cu.installed_build, cu.time.sleep, cu.UNVERIFIED = real_ib, real_sleep, real_unv
            self.assertEqual(rc, 0)
            written = json.loads(out_path.read_text(encoding="utf-8"))
            sidecar = json.loads((Path(tmp) / "unverified" / "word-unverified.json").read_text(encoding="utf-8"))
            self.assertTrue(written and sidecar)
            for rec in written + sidecar:
                for key in ("bounds", "captureProfile", "size"):
                    self.assertNotIn(key, rec)
            self.assertIn("; no bounds: the window moved or changed size during the capture", buf.getvalue())
            self.assertNotIn("bounds recorded under", buf.getvalue())

    def test_concurrent_create_or_modify_is_never_overwritten(self):
        root = self._window_tree()
        win = type("W", (), {"monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
                             "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1)})()
        real_ib, real_sleep, real_unv = cu.installed_build, cu.time.sleep, cu.UNVERIFIED
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "home.json"
            cu.installed_build = lambda: BUILD
            cu.time.sleep = lambda s: None
            cu.UNVERIFIED = Path(tmp) / "unverified"
            try:
                # 1. File created concurrently during a non-merge capture is not overwritten.
                def uia_creates_file():
                    out_path.write_text('[{"id": "word.concurrent"}]\n', encoding="utf-8")
                    return type("U", (), {"element": lambda self, h: root})()

                launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                          "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                          "language": lambda self: 1033, "check_alone": lambda self: None,
                                          "close": lambda self: None})()
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = cu.main(["--app", "word", "--tab", "Home", "--out", str(out_path)],
                                 launcher=lambda app: launched, uia_factory=uia_creates_file, win_factory=lambda: win)
                self.assertEqual(rc, 1)
                self.assertEqual(out_path.read_text(encoding="utf-8"), '[{"id": "word.concurrent"}]\n')

                # 2. File modified concurrently during a --merge capture is not overwritten.
                def uia_modifies_file():
                    out_path.write_text('[{"id": "word.edited"}]\n', encoding="utf-8")
                    return type("U", (), {"element": lambda self, h: root})()

                with contextlib.redirect_stderr(io.StringIO()):
                    rc = cu.main(["--app", "word", "--tab", "Home", "--merge", "--out", str(out_path)],
                                 launcher=lambda app: launched, uia_factory=uia_modifies_file, win_factory=lambda: win)
                self.assertEqual(rc, 1)
                self.assertEqual(out_path.read_text(encoding="utf-8"), '[{"id": "word.edited"}]\n')

                # 3. During transactional publish, a concurrent atomic save or write after byte comparison and before
                # MoveFileTransactedW is kernel-blocked (ERROR_TRANSACTIONAL_CONFLICT) so editor work is never lost.
                import os
                orig_bytes = out_path.read_bytes()
                editor_tmp = out_path.with_name("editor.tmp")
                editor_tmp.write_text('[{"id": "word.saved_during_tx"}]\n', encoding="utf-8")
                conflict_errors = []

                def attempt_concurrent_atomic_save_after_check(enlisted_dst):
                    with self.assertRaises(OSError) as ctx_os:
                        os.replace(editor_tmp, enlisted_dst)
                    conflict_errors.append(ctx_os.exception.winerror)
                    with self.assertRaises(OSError) as ctx_write:
                        Path(enlisted_dst).write_text('[{"id": "word.in_place"}]\n', encoding="utf-8")
                    conflict_errors.append(ctx_write.exception.winerror)

                cu.publish({out_path: '[{"id": "word.ours"}]\n'}, expected_bytes={out_path: orig_bytes},
                           on_enlisted=attempt_concurrent_atomic_save_after_check)
                self.assertEqual(conflict_errors[0], 6800)
                self.assertEqual(len(conflict_errors), 2)
                self.assertEqual(editor_tmp.read_text(encoding="utf-8"), '[{"id": "word.saved_during_tx"}]\n')
                self.assertEqual(out_path.read_text(encoding="utf-8"), '[{"id": "word.ours"}]\n')

                # 4. If a failure occurs while enlisted before commit, KTM rolls back leaving destination untouched.
                orig_bytes2 = out_path.read_bytes()
                with self.assertRaises(cu.Refused):
                    cu.publish({out_path: '[{"id": "word.ours2"}]\n'}, expected_bytes={out_path: orig_bytes2},
                               on_enlisted=lambda d: (_ for _ in ()).throw(cu.Refused("aborted in tx")))
                self.assertEqual(out_path.read_bytes(), orig_bytes2)

                # 5. Rollback of a newly created output does not delete concurrent edits made before a second file fails.
                new_out = Path(tmp) / "fresh.json"
                second_out = Path(tmp) / "sidecar.json"

                def link_edits_first_then_fails_second(src, dst):
                    if Path(dst) == new_out:
                        os.link(src, dst)
                        return
                    new_out.write_text('[{"id": "word.annotated_by_operator"}]\n', encoding="utf-8")
                    raise OSError("simulated failure on second output")

                with self.assertRaises(OSError):
                    cu.publish({new_out: '[{"id": "word.initial"}]\n', second_out: '[]\n'},
                               link=link_edits_first_then_fails_second, create_only={new_out, second_out})
                self.assertTrue(new_out.exists())
                self.assertEqual(new_out.read_text(encoding="utf-8"), '[{"id": "word.annotated_by_operator"}]\n')

                # 6. If rollback restoration fails due to a sharing violation, the backup copy is preserved and reported.
                import ctypes
                first_existing = Path(tmp) / "first_existing.json"
                second_existing = Path(tmp) / "second_existing.json"
                first_existing.write_text('[{"id": "word.original_recovery"}]\n', encoding="utf-8")
                second_existing.write_text('[{"id": "word.second_orig"}]\n', encoding="utf-8")
                lock_handles = []

                def rename_locks_first_then_fails_second(src, dst):
                    if Path(dst) == first_existing:
                        os.replace(src, dst)
                        # Open first_existing without FILE_SHARE_DELETE (share=1, FILE_SHARE_READ only) so rollback fails.
                        h = ctypes.windll.kernel32.CreateFileW(
                            str(first_existing), 0x80000000, 1, None, 3, 0, None
                        )
                        lock_handles.append(h)
                        return
                    raise OSError("simulated failure on second output")

                err_buf = io.StringIO()
                try:
                    with contextlib.redirect_stderr(err_buf), self.assertRaises(OSError):
                        cu.publish({first_existing: '[{"id": "word.new1"}]\n',
                                    second_existing: '[{"id": "word.new2"}]\n'},
                                   rename=rename_locks_first_then_fails_second)
                finally:
                    for h in lock_handles:
                        ctypes.windll.kernel32.CloseHandle(h)
                backups = list(Path(tmp).glob("first_existing.json.*.old"))
                self.assertEqual(len(backups), 1)
                self.assertEqual(backups[0].read_text(encoding="utf-8"), '[{"id": "word.original_recovery"}]\n')
                self.assertIn("backup kept at", err_buf.getvalue())

                # 7. If rollback deletion of a newly created output fails due to a sharing violation, publish reports it.
                first_new_locked = Path(tmp) / "first_new_locked.json"
                second_new_locked = Path(tmp) / "second_new_locked.json"
                new_lock_handles = []

                def link_locks_first_then_fails_second(src, dst):
                    if Path(dst) == first_new_locked:
                        os.link(src, dst)
                        h = ctypes.windll.kernel32.CreateFileW(
                            str(first_new_locked), 0x80000000, 1, None, 3, 0, None
                        )
                        new_lock_handles.append(h)
                        return
                    raise OSError("simulated failure on second newly created output")

                err_buf_new = io.StringIO()
                try:
                    with contextlib.redirect_stderr(err_buf_new), self.assertRaises(OSError) as cm_new:
                        cu.publish({first_new_locked: '[{"id": "word.new_locked"}]\n',
                                    second_new_locked: '[]\n'},
                                   link=link_locks_first_then_fails_second,
                                   create_only={first_new_locked, second_new_locked})
                finally:
                    for h in new_lock_handles:
                        ctypes.windll.kernel32.CloseHandle(h)
                self.assertIn("rollback could not remove newly created", err_buf_new.getvalue())
                self.assertIn(str(first_new_locked), err_buf_new.getvalue())
                if hasattr(cm_new.exception, "__notes__"):
                    self.assertTrue(any("rollback could not remove newly created" in n for n in cm_new.exception.__notes__))

                # 8. Sequential --tab captures with --merge preserve unverified records from earlier tabs in the sidecar.
                seq_out = Path(tmp) / "seq_ribbon.json"
                home_tab, home_lower = home()
                home_tab.select = lambda: None
                home_lower.rect = (0, 80, 1920, 200)
                insert_tab = E("TabItem", "Insert", "TabInsert", key="Alt, N", rect=(80, 40, 140, 70))
                insert_tab.select = lambda: None
                insert_lower = E("Pane", "Lower Ribbon", rect=(0, 80, 1920, 200), kids=[
                    E("Group", "Insert", kids=[
                        E("Group", "Pages", kids=[
                            E("Button", "Blank Page", "BlankPageInsert", rect=(10, 90, 60, 156)),
                        ]),
                        E("Group", "New", kids=[
                            E("Button", "Addin Insert", "UnknownInsertBtn", rect=(70, 90, 120, 156)),
                        ]),
                    ]),
                ])
                active_tab = ["Home"]

                def select_home():
                    active_tab[0] = "Home"

                def select_insert():
                    active_tab[0] = "Insert"

                home_tab.select = select_home
                insert_tab.select = select_insert

                def multi_tab_root():
                    lower_el = home_lower if active_tab[0] == "Home" else insert_lower
                    return E("Window", "Document1 - Word", kids=[
                        E("Tab", "Ribbon Tabs", kids=[home_tab, insert_tab]),
                        lower_el,
                    ])

                seq_uia = type("U", (), {"element": lambda self, h: multi_tab_root()})()
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_home = cu.main(["--app", "word", "--tab", "Home", "--out", str(seq_out)],
                                      launcher=lambda app: launched, uia_factory=lambda: seq_uia, win_factory=lambda: win)
                    rc_ins = cu.main(["--app", "word", "--tab", "Insert", "--merge", "--out", str(seq_out)],
                                     launcher=lambda app: launched, uia_factory=lambda: seq_uia, win_factory=lambda: win)
                self.assertEqual((rc_home, rc_ins), (0, 0))
                merged_main = {r["id"] for r in json.loads(seq_out.read_text(encoding="utf-8"))}
                merged_sidecar = {r["id"] for r in json.loads(
                    (Path(tmp) / "unverified" / "word-unverified.json").read_text(encoding="utf-8")
                )}
                self.assertIn("word.home", merged_main)
                self.assertIn("word.insert", merged_main)
                self.assertIn("word.insert.pages", merged_main)
                self.assertIn("word.home.adobe-acrobat", merged_sidecar)
                self.assertIn("word.insert.new", merged_sidecar)

                # 9. An unpopulated or unstable Ribbon Tabs container is refused rather than publishing [].
                empty_tabs_out = Path(tmp) / "empty_tabs.json"
                empty_tabs_root = E("Window", "Document1 - Word", kids=[
                    E("Tab", "Ribbon Tabs", kids=[]),
                    home_lower,
                ])
                empty_tabs_uia = type("U", (), {"element": lambda self, h: empty_tabs_root})()
                clock = [0.0]

                def fast_monotonic():
                    val = clock[0]
                    clock[0] += 2.0
                    return val

                real_mono = cu.time.monotonic
                cu.time.monotonic = fast_monotonic
                try:
                    err_empty = io.StringIO()
                    with contextlib.redirect_stderr(err_empty):
                        rc_empty = cu.main(["--app", "word", "--all-tabs", "--out", str(empty_tabs_out)],
                                           launcher=lambda app: launched, uia_factory=lambda: empty_tabs_uia,
                                           win_factory=lambda: win)
                    self.assertEqual(rc_empty, 1)
                    self.assertFalse(empty_tabs_out.exists())
                    self.assertIn("ribbon tabs did not populate or stabilise", err_empty.getvalue())
                finally:
                    cu.time.monotonic = real_mono

                # 10. Clearing the live Lower Ribbon after lower_for_tab (during the second check_alone) does not
                # discard the validated snapshot.
                snap_out = Path(tmp) / "snap_home.json"
                snap_root = self._window_tree()
                snap_lower = next(c for c in snap_root.kids if c.name == "Lower Ribbon")
                check_calls = [0]

                def check_alone_clears_lower(_self=None):
                    check_calls[0] += 1
                    if check_calls[0] >= 2:
                        snap_lower.kids = []

                snap_launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                               "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                               "language": lambda self: 1033, "check_alone": check_alone_clears_lower,
                                               "close": lambda self: None})()
                snap_uia = type("U", (), {"element": lambda self, h: snap_root})()
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_snap = cu.main(["--app", "word", "--tab", "Home", "--out", str(snap_out)],
                                      launcher=lambda app: snap_launched, uia_factory=lambda: snap_uia,
                                      win_factory=lambda: win)
                self.assertEqual(rc_snap, 0)
                self.assertEqual(len(json.loads(snap_out.read_text(encoding="utf-8"))), 11)

                # 11. Capturing an entirely unverified tab succeeds and publishes its records to the unverified sidecar.
                unv_only_out = Path(tmp) / "acrobat_only.json"
                unv_sidecar_dir = Path(tmp) / "unverified_only"
                cu.UNVERIFIED = unv_sidecar_dir
                acrobat_tab = E("TabItem", "Acrobat", "ThirdPartyTab", key="Alt, B", rect=(80, 40, 140, 70))
                acrobat_tab.select = lambda: None
                acrobat_lower = E("Pane", "Lower Ribbon", rect=(0, 80, 1920, 200), kids=[
                    E("Group", "Acrobat", kids=[
                        E("Group", "Create", kids=[
                            E("Button", "Create PDF", "AcrobatCreate", rect=(10, 90, 60, 156)),
                        ]),
                    ]),
                ])
                acrobat_root = E("Window", "Document1 - Word", kids=[
                    E("Tab", "Ribbon Tabs", kids=[acrobat_tab]),
                    acrobat_lower,
                ])
                acrobat_uia = type("U", (), {"element": lambda self, h: acrobat_root})()
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_acrobat = cu.main(["--app", "word", "--tab", "Acrobat", "--out", str(unv_only_out)],
                                         launcher=lambda app: launched, uia_factory=lambda: acrobat_uia,
                                         win_factory=lambda: win)
                self.assertEqual(rc_acrobat, 0)
                self.assertEqual(json.loads(unv_only_out.read_text(encoding="utf-8")), [])
                sidecar_recs = json.loads((unv_sidecar_dir / "word-unverified.json").read_text(encoding="utf-8"))
                self.assertEqual([r["kind"] for r in sidecar_recs], ["tab", "group", "control"])

                # 12. Separate fresh --out captures without --merge preserve earlier unverified records in the shared
                # sidecar and refuse concurrent modification of the sidecar.
                sep_sidecar_dir = Path(tmp) / "unverified_sep"
                cu.UNVERIFIED = sep_sidecar_dir
                sep_home_out = Path(tmp) / "sep_home.json"
                sep_ins_out = Path(tmp) / "sep_insert.json"
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_sh = cu.main(["--app", "word", "--tab", "Home", "--out", str(sep_home_out)],
                                    launcher=lambda app: launched, uia_factory=lambda: seq_uia, win_factory=lambda: win)
                    rc_si = cu.main(["--app", "word", "--tab", "Insert", "--out", str(sep_ins_out)],
                                    launcher=lambda app: launched, uia_factory=lambda: seq_uia, win_factory=lambda: win)
                self.assertEqual((rc_sh, rc_si), (0, 0))
                sep_sidecar_ids = {
                    r["id"] for r in json.loads((sep_sidecar_dir / "word-unverified.json").read_text(encoding="utf-8"))
                }
                self.assertIn("word.home.adobe-acrobat", sep_sidecar_ids)
                self.assertIn("word.insert.new", sep_sidecar_ids)
            finally:
                cu.installed_build, cu.time.sleep, cu.UNVERIFIED = real_ib, real_sleep, real_unv


class ShellChrome(unittest.TestCase):
    def test_bidi_and_control_chars_are_stripped_from_element_names(self):
        self.assertEqual(
            cu.strip_control_chars("\u202a1 day ago\u202c\u0001\u200b"),
            "1 day ago",
        )
        raw = type("R", (), {
            "CurrentName": "\u202aEditor (F7)\u202c",
            "CurrentAutomationId": "WritingAssistanceCheckDocument",
            "CurrentAccessKey": "",
            "CurrentClassName": "",
            "CurrentControlType": 50000,
            "CurrentIsOffscreen": 1,
            "CurrentBoundingRectangle": type("Rect", (), {"left": 0, "top": 0, "right": 10, "bottom": 10})(),
        })()
        uia = type("U", (), {"type_name": lambda self, tid: "Button"})()
        el = cu.Element(uia, raw)
        self.assertEqual(el.name, "Editor (F7)")
        self.assertTrue(el.is_offscreen)

    def test_account_and_email_labels_are_sanitised(self):
        self.assertEqual(cu.sanitize_shell_label("Derick Payne", uia_id="MeControlWidget"), "Account")
        self.assertEqual(cu.sanitize_shell_label("user@example.org"), "Account")
        self.assertEqual(cu.sanitize_shell_label("\u202aSave\u202c", id_mso="FileSave"), "Save")

    def test_powerpoint_window_handle_falls_back_to_main_window_discovery(self):
        launched = cu.Launched.__new__(cu.Launched)
        launched.key = "powerpoint"
        launched.started = 42
        launched.app = type("A", (), {})()  # no integer HWND or ActiveWindow.HWND
        real_win, real_wait = cu.Win, cu.wait_for
        cu.Win = lambda: type("W", (), {
            "main_window": lambda self, pid, cls=None: 9001 if (pid, cls) == (42, "PPTFrameClass") else None
        })()
        cu.wait_for = lambda fn, seconds=0, step=0: fn()
        try:
            self.assertEqual(launched.window_handle(), 9001)
        finally:
            cu.Win, cu.wait_for = real_win, real_wait

    def test_effective_shell_resolves_per_app_and_prunes_excluded_subtrees(self):
        records = json.loads((cu.INVENTORY / "shell" / "chrome.json").read_text(encoding="utf-8"))
        self.assertTrue(cu.validate_shell_chrome(records))

        # 1. Word retains editingMode and its three child mode items, plus autosave.
        word_eff = cu.effective_shell(records, "word")
        word_ids = {r["id"] for r in word_eff}
        for needed in (
            "shell.tabrow.editingMode",
            "shell.tabrow.editingMode.editing",
            "shell.tabrow.editingMode.reviewing",
            "shell.tabrow.editingMode.viewing",
            "shell.titlebar.autosave",
            "shell.qat.autosave",
        ):
            self.assertIn(needed, word_ids)

        # 2. Excel replaces the tab row without editingMode, pruning all three mode items and the keytip with zero orphans.
        excel_eff = cu.effective_shell(records, "excel")
        excel_by_id = {r["id"]: r for r in excel_eff}
        for excluded in (
            "shell.tabrow.editingMode",
            "shell.tabrow.editingMode.editing",
            "shell.tabrow.editingMode.reviewing",
            "shell.tabrow.editingMode.viewing",
            "shell.keytips.editingMode",
            "shell.qat.redo",
        ):
            self.assertNotIn(excluded, excel_by_id)
        self.assertIn("excel.shell.qat.redo", excel_by_id)
        self.assertEqual(excel_by_id["excel.shell.qat.redo"]["controlType"], "splitButton")
        # Retained descendants under share remap their parent to excel.shell.tabrow.share.
        self.assertEqual(excel_by_id["shell.tabrow.share.share"]["parent"], "excel.shell.tabrow.share")
        for r in excel_eff:
            if r.get("parent"):
                self.assertIn(r["parent"], excel_by_id)

        # 3. PowerPoint includes SlideShowFromBeginning on QAT and Present in Teams on tab row, and has moved QAT customize children.
        ppt_eff = cu.effective_shell(records, "powerpoint")
        ppt_by_id = {r["id"]: r for r in ppt_eff}
        self.assertIn("powerpoint.shell.qat.fromBeginning", ppt_by_id)
        self.assertIn("powerpoint.shell.tabrow.presentInTeams", ppt_by_id)
        self.assertNotIn("shell.tabrow.editingMode", ppt_by_id)
        self.assertEqual(
            ppt_by_id["powerpoint.shell.qat.customize.automatically-save"]["parent"],
            "powerpoint.shell.qat.customize",
        )

        # 4. Visio and Project omit autosave; Visio prunes menu items under its direct Share... button;
        #    Project moves search from title bar to tab row with app-specific search children inside the anchor;
        #    both retain KeyTips layer.
        visio_eff = cu.effective_shell(records, "visio")
        visio_ids = {r["id"] for r in visio_eff}
        self.assertNotIn("shell.titlebar.autosave", visio_ids)
        self.assertNotIn("shell.qat.autosave", visio_ids)
        self.assertIn("visio.shell.tabrow.closeDocument", visio_ids)
        self.assertIn("visio.shell.qat.undo.dropdown", visio_ids)
        self.assertNotIn("shell.tabrow.share.share", visio_ids)
        self.assertNotIn("shell.tabrow.share.copy-link", visio_ids)
        self.assertNotIn("shell.tabrow.share.manage-access", visio_ids)
        self.assertIn("shell.keytips.layer", visio_ids)
        self.assertIn("visio.shell.keytips.save", visio_ids)
        self.assertNotIn("shell.keytips.autosave", visio_ids)

        proj_by_id = {r["id"]: r for r in cu.effective_shell(records, "project")}
        self.assertNotIn("shell.titlebar.autosave", proj_by_id)
        self.assertNotIn("shell.qat.autosave", proj_by_id)
        self.assertNotIn("shell.titlebar.search", proj_by_id)
        self.assertIn("project.shell.tabrow.search", proj_by_id)
        self.assertIn("project.shell.search.input", proj_by_id)
        self.assertEqual(proj_by_id["project.shell.search.input"]["parent"], "project.shell.tabrow.search")
        anchor_b = proj_by_id["project.shell.tabrow.search"]["bounds"]
        input_b = proj_by_id["project.shell.search.input"]["bounds"]
        self.assertGreaterEqual(input_b["x"], anchor_b["x"])
        self.assertGreaterEqual(input_b["y"], anchor_b["y"])
        self.assertLessEqual(input_b["x"] + input_b["width"], anchor_b["x"] + anchor_b["width"])
        self.assertLessEqual(input_b["y"] + input_b["height"], anchor_b["y"] + anchor_b["height"])
        self.assertIn("shell.keytips.layer", proj_by_id)
        self.assertIn("project.shell.keytips.search", proj_by_id)
        self.assertNotIn("shell.keytips.autosave", proj_by_id)

        # 5. Outlook explorer and compose contexts resolve independently, exclude each other's context-only commands,
        #    and retain full title bar controls (systemMenu, qat, caption, search, account, minimize, maximize, close).
        ol_exp = {r["id"] for r in cu.effective_shell(records, "outlook", window="explorer")}
        ol_cmp = {r["id"] for r in cu.effective_shell(records, "outlook", window="compose")}
        self.assertIn("outlook.explorer.shell.qat.sendReceiveAll", ol_exp)
        self.assertIn("outlook.explorer.shell.qat.findContactCombo", ol_exp)
        self.assertNotIn("outlook.compose.shell.qat.save", ol_exp)
        self.assertIn("outlook.compose.shell.qat.save", ol_cmp)
        self.assertIn("outlook.compose.shell.qat.redo", ol_cmp)
        self.assertNotIn("outlook.explorer.shell.qat.sendReceiveAll", ol_cmp)
        self.assertNotIn("outlook.explorer.shell.qat.findContactCombo", ol_cmp)
        for tail in ("systemMenu", "qat", "caption", "search", "account", "minimize", "maximize", "close"):
            self.assertIn(f"outlook.explorer.shell.titlebar.{tail}", ol_exp)
            self.assertIn(f"outlook.compose.shell.titlebar.{tail}", ol_cmp)
        self.assertIn("shell.keytips.layer", ol_exp)
        self.assertIn("outlook.explorer.shell.keytips.sendReceiveAll", ol_exp)
        self.assertIn("shell.keytips.layer", ol_cmp)
        self.assertIn("outlook.compose.shell.keytips.save", ol_cmp)

    def test_effective_shell_handles_thousand_deep_shared_and_override_chains(self):
        records = [{"id": "shell.root", "app": "shell", "surface": "shell", "type": "window", "name": "Root", "parent": None}]
        parent = "shell.root"
        for i in range(1100):
            rid = f"shell.deep.{i}"
            records.append({"id": rid, "app": "shell", "surface": "shell", "type": "group", "name": f"Deep {i}", "parent": parent})
            parent = rid
        records.append({"id": "excel.shell.extra", "app": "excel", "surface": "shell", "type": "window", "name": "Extra", "parent": None})
        eparent = "excel.shell.extra"
        for i in range(1100):
            rid = f"excel.shell.extra.{i}"
            records.append({"id": rid, "app": "excel", "surface": "shell", "type": "group", "name": f"Extra {i}", "parent": eparent})
            eparent = rid
        resolved = cu.effective_shell(records, "excel")
        self.assertEqual(len(resolved), 2202)
        self.assertEqual(resolved[1100]["id"], "shell.deep.1099")
        self.assertEqual(resolved[-1]["id"], "excel.shell.extra.1099")

    def test_validate_shell_chrome_refuses_missing_records_or_missing_bounds(self):
        # Unmeasured template records from build_shell_chrome_records are refused without live UIA measurements.
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(cu.build_shell_chrome_records(BUILD))

        base = json.loads((cu.INVENTORY / "shell" / "chrome.json").read_text(encoding="utf-8"))
        # Missing a required record is refused.
        without_search = [r for r in base if r["id"] != "shell.titlebar.search" and r.get("parent") != "shell.titlebar.search"]
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(without_search)

        # Missing bounds on a live-captured record is refused.
        no_bounds = [dict(r) for r in base]
        target = next(r for r in no_bounds if r["id"] == "shell.region.titlebar")
        target.pop("bounds", None)
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(no_bounds)

        # Zero width/height on a live-captured record is refused.
        zero_bounds = [dict(r) for r in base]
        target_z = next(r for r in zero_bounds if r["id"] == "project.shell.tabrow.search")
        target_z["bounds"] = {"x": 387, "y": 48, "width": 0, "height": 30}
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(zero_bounds)

        # Inline child falling outside its parent container bounds is refused.
        outside_parent = [dict(r) for r in base]
        target_p = next(r for r in outside_parent if r["id"] == "project.shell.search.input")
        target_p["bounds"] = {"x": 825, "y": 16, "width": 293, "height": 18}
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(outside_parent)

        # Wrong record kind (e.g. changing shell.statusbar.customizeMenu from contextMenu to region) is refused.
        wrong_kind = [dict(r) for r in base]
        target_k = next(r for r in wrong_kind if r["id"] == "shell.statusbar.customizeMenu")
        target_k["kind"] = "region"
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(wrong_kind)

        # Wrong controlType on a canonical record is refused.
        wrong_ctype = [dict(r) for r in base]
        target_ct = next(r for r in wrong_ctype if r["id"] == "shell.qat.save")
        target_ct["controlType"] = "toggleButton"
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(wrong_ctype)

        # Deleting required per-app override records is refused.
        for per_app_id in (
            "powerpoint.shell.qat.save",
            "excel.shell.tabrow.comments",
            "visio.shell.qat.redo",
        ):
            missing_per_app = [r for r in base if r["id"] != per_app_id and r.get("parent") != per_app_id]
            with self.assertRaises(cu.Refused):
                cu.validate_shell_chrome(missing_per_app)

        # Mutating canonical idMso / uiaId on any canonical record (e.g. shell.qat.customize.save) is refused.
        wrong_ident = [dict(r) for r in base]
        target_id = next(r for r in wrong_ident if r["id"] == "shell.qat.customize.save")
        target_id["idMso"] = "FileOpenUsingBackstage"
        target_id["uiaId"] = "FileOpenUsingBackstage"
        with self.assertRaises(cu.Refused):
            cu.validate_shell_chrome(wrong_ident)

        # Non-string or blank behaviour/label/source (such as None, 123, [] or "") is refused.
        for bad_val in (None, 123, [], "   "):
            bad_beh = [dict(r) for r in base]
            bad_beh[0]["behaviour"] = bad_val
            with self.assertRaises(cu.Refused):
                cu.validate_shell_chrome(bad_beh)

    def test_main_shell_writes_and_merges_valid_inventory(self):
        real_ib, real_rb, real_sleep = cu.installed_build, cu.reference_build, cu.time.sleep
        cu.installed_build = lambda: BUILD
        cu.reference_build = lambda app="Word": BUILD
        cu.time.sleep = lambda s: None
        committed = json.loads((cu.INVENTORY / "shell" / "chrome.json").read_text(encoding="utf-8"))
        expand_events = []

        def make_minimal_root():
            tab, lower = home()
            tab.select = lambda: None
            lower.rect = (0, 78, 1920, 178)
            tabs_bar = E("Tab", "Ribbon Tabs", rect=(58, 48, 1908, 78), kids=[tab])
            return E("Window", "Document1 - Word", kids=[tabs_bar, lower])

        def make_shell_root(overrides=None, app_name="word"):
            overrides = overrides or {}
            tab, lower = home()
            tab.select = lambda: None
            lower.rect = (0, 78, 1920, 178)
            tabs_bar = E("Tab", "Ribbon Tabs", rect=(58, 48, 1908, 78), kids=[tab])
            top_kids = [tabs_bar, lower]
            deferred_groups = {}
            trigger_map = {
                "qat.customize.": "qat.customize",
                "tabrow.editingMode.": "tabrow.editingMode",
                "tabrow.share.": "tabrow.share",
                "ribbonDisplay.": "ribbonDisplay.button",
                "search.": "titlebar.search",
                "statusbar.customizeMenu": "statusbar.bar",
                "backstage.": "tabrow.file",
            }
            trigger_els = {}
            keytip_els = []
            eff_records = cu.effective_shell(committed, app_name)
            target_bounds_by_tail = {}
            for rec in eff_records:
                if ".keytips." not in rec["id"] and rec.get("kind") != "menuItem" and "bounds" in rec:
                    tail = rec["id"].split(".")[-1]
                    target_bounds_by_tail.setdefault(tail, overrides.get(rec["id"], rec["bounds"]))
            for rec in eff_records:
                if rec.get("app") == "outlook" or "bounds" not in rec:
                    continue
                rid = rec["id"]
                sid = "shell." + rid.split(".shell.", 1)[1] if ".shell." in rid else rid
                if sid in ("shell.region.ribbon", "shell.tabrow.tabs", "shell.keytips.layer"):
                    continue
                if sid.startswith("shell.keytips."):
                    # Live Office exposes KeyTip badges as Pane elements named with the keytip sequence (e.g. "2",
                    # "ZP", "F"); derive fixture badge rects from target controls rather than reading committed KeyTip
                    # bounds so the test proves live badge observation rather than echoing committed KeyTip coordinates.
                    if rid in overrides:
                        b = overrides[rid]
                    else:
                        tail = rid.split(".")[-1]
                        tb = target_bounds_by_tail[tail]
                        kt = rec.get("keytip", "1")
                        bw = 15 if len(kt) == 1 else 20
                        bh = 19 if app_name in ("visio", "project") else 17
                        bx = tb["x"] + max(0, (tb["width"] - bw) // 2)
                        by = tb["y"] + min(tb["height"] - 4, 14)
                        b = {"x": bx, "y": by, "width": bw, "height": bh}
                    rect = (b["x"], b["y"], b["x"] + b["width"], b["y"] + b["height"])
                    keytip_els.append(E("Pane", rec["keytip"], "", rect=rect))
                    continue
                b = overrides.get(rid, rec["bounds"])
                rect = (b["x"], b["y"], b["x"] + b["width"], b["y"] + b["height"])
                aid = rec.get("uiaId") or rec.get("idMso") or ""
                if sid == "shell.titlebar.qat":
                    ctype = "ToolBar"
                elif sid == "shell.statusbar.zoomSlider":
                    ctype = "Slider"
                elif sid in ("shell.region.statusbar", "shell.statusbar.bar"):
                    ctype = "StatusBar"
                elif sid == "shell.qat.undo" or rec.get("controlType") == "splitButton":
                    ctype = "SplitButton"
                elif rec.get("kind") == "menuItem":
                    ctype = "MenuItem"
                elif rec.get("kind") == "group":
                    ctype = "Group"
                elif rec.get("kind") == "region":
                    ctype = "Pane"
                elif rec.get("kind") == "contextMenu":
                    ctype = "Menu"
                elif rec.get("controlType") == "label":
                    ctype = "Text"
                else:
                    ctype = "Button"
                access_key = f"Alt, {rec['keytip']}" if rec.get("keytip") else ""
                el = E(ctype, rec["label"], aid, key=access_key, rect=rect)
                prefix = rid.split("shell.")[0] + "shell."
                deferred_to = None
                for child_seg, trig_seg in trigger_map.items():
                    if sid.startswith("shell." + child_seg) and sid not in (
                        "shell." + trig_seg,
                        "shell.search.input",
                        "shell.search.voice",
                    ):
                        if trig_seg == "titlebar.search" and prefix == "project.shell.":
                            deferred_to = "project.shell.tabrow.search"
                        else:
                            deferred_to = prefix + trig_seg
                        break
                if deferred_to:
                    deferred_groups.setdefault(deferred_to, []).append(el)
                else:
                    top_kids.append(el)
                    trigger_els[rid] = el

            app_titles = {
                "word": "Document1 - Word",
                "excel": "Book1 - Excel",
                "powerpoint": "Presentation1 - PowerPoint",
                "visio": "Drawing1 - Visio Professional",
                "project": "Project1 - Project Professional",
            }
            win_el = E("Window", app_titles.get(app_name, "Document1 - Word"), rect=(0, 0, 1920, 1080), kids=top_kids)
            merged_deferred = {}
            for trig_id, popup_els in deferred_groups.items():
                fallback_id = "shell." + trig_id.split(".shell.", 1)[1] if ".shell." in trig_id else trig_id
                resolved_id = trig_id if trig_id in trigger_els else fallback_id
                if resolved_id in trigger_els:
                    merged_deferred.setdefault(resolved_id, []).extend(popup_els)
                else:
                    top_kids.extend(popup_els)
            for resolved_id, popup_els in merged_deferred.items():
                trig = trigger_els[resolved_id]
                sid = "shell." + resolved_id.split(".shell.", 1)[1] if ".shell." in resolved_id else resolved_id
                if sid == "shell.statusbar.bar":
                    def _make_context_dismiss(t_id, p_els):
                        def _ctx():
                            expand_events.append(("context_menu", t_id))
                            for pe in p_els:
                                if pe not in win_el.kids:
                                    win_el.kids.append(pe)

                        def _dis():
                            expand_events.append(("dismiss", t_id))
                            for pe in p_els:
                                if pe in win_el.kids:
                                    win_el.kids.remove(pe)

                        return _ctx, _dis

                    trig.on_context_menu, trig.on_dismiss = _make_context_dismiss(resolved_id, popup_els)
                elif sid == "shell.tabrow.file":
                    trig.pattern = lambda name: (object() if name == "select" else None)

                    def _make_select_dismiss(t_id, p_els):
                        def _sel():
                            expand_events.append(("select", t_id))
                            for pe in p_els:
                                if pe not in win_el.kids:
                                    win_el.kids.append(pe)

                        def _dis():
                            expand_events.append(("dismiss", t_id))
                            for pe in p_els:
                                if pe in win_el.kids:
                                    win_el.kids.remove(pe)

                        return _sel, _dis

                    trig.select, trig.on_dismiss = _make_select_dismiss(resolved_id, popup_els)
                else:
                    state_box = [0]
                    trig.expand_state = lambda s=state_box: s[0]

                    def _make_expand_collapse(t_id, p_els, s=state_box):
                        def _exp():
                            s[0] = 1
                            expand_events.append(("expand", t_id))
                            for pe in p_els:
                                if pe not in win_el.kids:
                                    win_el.kids.append(pe)

                        def _col():
                            s[0] = 0
                            expand_events.append(("collapse", t_id))
                            for pe in p_els:
                                if pe in win_el.kids:
                                    win_el.kids.remove(pe)

                        return _exp, _col

                    trig.expand, trig.collapse = _make_expand_collapse(resolved_id, popup_els)

            def _on_keytips(active):
                expand_events.append(("keytips_on" if active else "keytips_off", "window"))
                for ke in keytip_els:
                    if active and ke not in win_el.kids:
                        win_el.kids.append(ke)
                    elif not active and ke in win_el.kids:
                        win_el.kids.remove(ke)

            win_el.on_keytips = _on_keytips
            return win_el

        launched = type("L", (), {
            "hwnd": 5, "proc": type("P", (), {"pid": 7})(),
            "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
            "language": lambda self: 1033, "check_alone": lambda self: None, "close": lambda self: None,
        })()
        good_win = type("W", (), {
            "monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
            "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1),
            "open_context_menu": lambda self, h, el: getattr(el, "on_context_menu", lambda: None)(),
            "activate_keytips": lambda self, h, root=None: getattr(root, "on_keytips", lambda _a: None)(True),
            "deactivate_keytips": lambda self, h, root=None: getattr(root, "on_keytips", lambda _a: None)(False),
            "dismiss_surface": lambda self, h, el=None: getattr(el, "on_dismiss", lambda: None)(),
        })()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = Path(tmp) / "shell" / "chrome.json"
                # 1. Verify fixture realism: no element has a record ID in automation_id, status bar / system menu
                #    do not have synthetic ExpandCollapse patterns, and E.children() yields fresh wrappers with
                #    distinct id() and identical runtime_id().
                sample_root = make_shell_root()
                first_pass = list(sample_root.children())
                second_pass = list(sample_root.children())
                self.assertNotEqual(id(first_pass[0]), id(second_pass[0]))
                self.assertEqual(first_pass[0].runtime_id(), second_pass[0].runtime_id())
                for el in [sample_root] + list(cu.descendants(sample_root, 25)):
                    self.assertFalse(el.automation_id.startswith("shell."))
                    self.assertNotIn(".shell.", el.automation_id)
                sb_el = next(e for e in sample_root.kids if e.control_type == "StatusBar" and e.name == "Status Bar Frame")
                sys_el = next(e for e in sample_root.kids if e.automation_id == "MenuBar")
                self.assertIsNone(getattr(sb_el, "expand_state", lambda: None)())
                self.assertIsNone(getattr(sys_el, "expand_state", lambda: None)())

                # 2. Failing launcher, empty window, minimal window (only Ribbon Tabs and Lower Ribbon),
                #    missing context-menu/KeyTips win support, no-op KeyTips (unchanged tree), failed collapse,
                #    or missing fhd-100 monitor must fail without publishing.
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(
                        cu.main(["--shell", "--out", str(out_path)],
                                launcher=lambda a: (_ for _ in ()).throw(OSError("no COM"))),
                        2,
                    )
                    self.assertFalse(out_path.exists())
                    self.assertEqual(
                        cu.main(["--shell", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E("Window", "Empty")})(),
                                win_factory=lambda: good_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    self.assertEqual(
                        cu.main(["--shell", "--app", "word", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: make_minimal_root()})(),
                                win_factory=lambda: good_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    no_interact_win = type("W", (), {
                        "monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
                        "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1),
                    })()
                    self.assertEqual(
                        cu.main(["--shell", "--app", "word", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E._wrap(make_shell_root())})(),
                                win_factory=lambda: no_interact_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    # Unchanged tree on KeyTips activation must not match existing Save button into shell.keytips.save.
                    noop_keytips_root = make_shell_root()
                    noop_keytips_root.on_keytips = lambda _active: None
                    self.assertEqual(
                        cu.main(["--shell", "--app", "word", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E._wrap(noop_keytips_root)})(),
                                win_factory=lambda: good_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    # Collapse exception or unclosed surface must refuse capture.
                    broken_collapse_root = make_shell_root()
                    qat_trig = next(e for e in broken_collapse_root.kids if e.name == "Customize Quick Access Toolbar")
                    qat_trig.collapse = lambda: (_ for _ in ()).throw(RuntimeError("collapse failed"))
                    self.assertEqual(
                        cu.main(["--shell", "--app", "word", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E._wrap(broken_collapse_root)})(),
                                win_factory=lambda: good_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    stuck_open_root = make_shell_root()
                    qat_stuck = next(e for e in stuck_open_root.kids if e.name == "Customize Quick Access Toolbar")
                    qat_stuck.collapse = lambda: None
                    self.assertEqual(
                        cu.main(["--shell", "--app", "word", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E._wrap(stuck_open_root)})(),
                                win_factory=lambda: good_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())
                    no_mon_win = type("W", (), {
                        "monitors": lambda self: [], "place": lambda self, h, m: None,
                        "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1),
                        "open_context_menu": good_win.open_context_menu,
                        "activate_keytips": good_win.activate_keytips,
                        "deactivate_keytips": good_win.deactivate_keytips,
                        "dismiss_surface": good_win.dismiss_surface,
                    })()
                    self.assertEqual(
                        cu.main(["--shell", "--out", str(out_path)],
                                launcher=lambda a: launched,
                                uia_factory=lambda: type("U", (), {"element": lambda self, h: E._wrap(make_shell_root())})(),
                                win_factory=lambda: no_mon_win),
                        1,
                    )
                    self.assertFalse(out_path.exists())

                # 3. Initial live --shell capture opens menus/Backstage/context-menu/KeyTips via their own interactions
                #    and distinguishes duplicate "Hide Quick Access Toolbar" labels across QAT and Ribbon Display Options.
                expand_events.clear()
                root_instance = [None]
                active_app = ["word"]

                def get_root():
                    if root_instance[0] is None:
                        root_instance[0] = make_shell_root(app_name=active_app[0])
                    return E._wrap(root_instance[0])

                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = cu.main(
                        ["--shell", "--out", str(out_path)],
                        launcher=lambda a: (active_app.__setitem__(0, a) or root_instance.__setitem__(0, None) or launched),
                        uia_factory=lambda: type("U", (), {"element": lambda self, h: get_root()})(),
                        win_factory=lambda: good_win,
                    )
                self.assertEqual(rc, 0)
                self.assertIn(("expand", "shell.qat.customize"), expand_events)
                self.assertIn(("collapse", "shell.qat.customize"), expand_events)
                self.assertIn(("expand", "shell.ribbonDisplay.button"), expand_events)
                self.assertIn(("collapse", "shell.ribbonDisplay.button"), expand_events)
                self.assertIn(("context_menu", "shell.statusbar.bar"), expand_events)
                self.assertIn(("dismiss", "shell.statusbar.bar"), expand_events)
                self.assertIn(("select", "shell.tabrow.file"), expand_events)
                self.assertIn(("dismiss", "shell.tabrow.file"), expand_events)
                self.assertIn(("keytips_on", "window"), expand_events)
                self.assertIn(("keytips_off", "window"), expand_events)
                data = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertGreaterEqual(len(data), 110)
                by_id = {r["id"]: r for r in data}
                self.assertEqual(by_id["shell.qat.customize.hide-quick-access-toolbar"]["bounds"]["x"], 261)
                self.assertEqual(by_id["shell.ribbonDisplay.hide-quick-access-toolbar"]["bounds"]["x"], 1712)
                self.assertEqual(
                    by_id["excel.shell.titlebar.caption"]["bounds"],
                    {"x": 287, "y": 0, "width": 497, "height": 48},
                )
                self.assertEqual(by_id["shell.keytips.save"]["label"], "Save KeyTip")
                self.assertEqual(
                    by_id["shell.keytips.save"]["bounds"],
                    {"x": 167, "y": 23, "width": 15, "height": 17},
                )
                self.assertEqual(
                    by_id["shell.keytips.layer"]["bounds"],
                    {"x": 0, "y": 0, "width": 1920, "height": 92},
                )
                bad_keytip_save = [
                    dict(r, bounds={"x": 161, "y": 9, "width": 28, "height": 29})
                    if r["id"] == "shell.keytips.save"
                    else r
                    for r in data
                ]
                with self.assertRaises(cu.Refused):
                    cu.validate_shell_chrome(bad_keytip_save)
                bad_ribbon_display = [
                    dict(r, bounds={"x": 261, "y": 465, "width": 234, "height": 28})
                    if r["id"] == "shell.ribbonDisplay.hide-quick-access-toolbar"
                    else r
                    for r in data
                ]
                with self.assertRaises(cu.Refused):
                    cu.validate_shell_chrome(bad_ribbon_display)
                self.assertEqual(ci.check([str(out_path)], require_behaviour=True, inventory=Path(tmp)), [])
                with tempfile.TemporaryDirectory() as stripped_tmp:
                    stripped_bounds_path = Path(stripped_tmp) / "shell" / "chrome.json"
                    stripped_bounds_path.parent.mkdir(parents=True, exist_ok=True)
                    stripped_records = [
                        {k: v for k, v in r.items() if k != "bounds"}
                        for r in data
                    ]
                    stripped_bounds_path.write_text(cu.render(stripped_records), encoding="utf-8")
                    self.assertTrue(
                        any(
                            "missing positive bounds" in p
                            for p in ci.check([str(stripped_bounds_path)], require_behaviour=True, inventory=Path(stripped_tmp))
                        )
                    )

                # 3b. Delayed asynchronous surface dismissal (closing on the 2nd UIA poll after PostMessageW Escape)
                #     succeeds via bounded polling; pre-existing hidden UIA nodes (both rect=None and is_offscreen=True
                #     with fixed positive rect before expand, revealed in place under the same runtime_id on expand,
                #     and reverting on collapse) are collected and verified closed on collapse; and lazily allocated
                #     hidden descendants retained after collapse do not trigger a false cleanup refusal.
                inplace_root = make_shell_root(app_name="word")
                hidden_item = E("MenuItem", "Hidden Inplace Item", "AutoSaveSwitch", rect=None)
                offscreen_item = E(
                    "MenuItem", "Offscreen Inplace Item", "OffscreenMenuCmd",
                    rect=(261, 67, 495, 95), is_offscreen=True,
                )
                retained_lazy_hidden = E("Pane", "Retained Lazy Hidden", "", rect=None)
                retained_lazy_offscreen = E(
                    "MenuItem", "Retained Lazy Offscreen", "",
                    rect=(261, 95, 495, 123), is_offscreen=True,
                )
                inplace_root.kids.extend([hidden_item, offscreen_item])
                qat_inplace_trig = next(e for e in inplace_root.kids if e.name == "Customize Quick Access Toolbar")
                orig_exp, orig_col = qat_inplace_trig.expand, qat_inplace_trig.collapse

                def inplace_exp():
                    orig_exp()
                    hidden_item.rect = (261, 39, 495, 67)
                    offscreen_item.is_offscreen = False
                    if retained_lazy_hidden not in inplace_root.kids:
                        inplace_root.kids.append(retained_lazy_hidden)
                    if retained_lazy_offscreen not in inplace_root.kids:
                        inplace_root.kids.append(retained_lazy_offscreen)

                def inplace_col():
                    orig_col()
                    hidden_item.rect = None
                    offscreen_item.is_offscreen = True
                    # retained_lazy_hidden and retained_lazy_offscreen remain in inplace_root.kids after collapse.

                qat_inplace_trig.expand, qat_inplace_trig.collapse = inplace_exp, inplace_col
                dismiss_delay = [0]
                orig_on_keytips = inplace_root.on_keytips

                def delayed_keytips(active):
                    if active:
                        orig_on_keytips(True)
                    else:
                        dismiss_delay[0] = 2

                inplace_root.on_keytips = delayed_keytips

                def get_inplace_root():
                    if dismiss_delay[0] > 0:
                        dismiss_delay[0] -= 1
                        if dismiss_delay[0] == 0:
                            orig_on_keytips(False)
                    return E._wrap(inplace_root)

                collected_inplace = cu._open_and_collect_shell_surface(
                    "qat.customize", qat_inplace_trig, inplace_root,
                    type("U", (), {"element": lambda self, h: get_inplace_root()})(),
                    good_win, launched,
                )
                self.assertTrue(any(e.runtime_id() == hidden_item.runtime_id() for e in collected_inplace))
                self.assertTrue(any(e.runtime_id() == offscreen_item.runtime_id() for e in collected_inplace))
                self.assertFalse(any(e.runtime_id() == retained_lazy_hidden.runtime_id() for e in collected_inplace))
                self.assertFalse(any(e.runtime_id() == retained_lazy_offscreen.runtime_id() for e in collected_inplace))
                collected_delayed_kt = cu._open_and_collect_shell_surface(
                    "keytips", None, inplace_root,
                    type("U", (), {"element": lambda self, h: get_inplace_root()})(),
                    good_win, launched,
                )
                self.assertGreaterEqual(len(collected_delayed_kt), 5)
                # If an offscreen-toggled node fails to revert to is_offscreen=True on collapse, cleanup refuses it.
                def _col_leave_offscreen_visible():
                    orig_col()
                    hidden_item.rect = None
                    # offscreen_item.is_offscreen remains False!

                qat_inplace_trig.collapse = _col_leave_offscreen_visible
                with self.assertRaises(cu.Refused):
                    cu._open_and_collect_shell_surface(
                        "qat.customize", qat_inplace_trig, inplace_root,
                        type("U", (), {"element": lambda self, h: get_inplace_root()})(),
                        good_win, launched,
                    )
                # If a provider replaces a visible KeyTip badge with a newly allocated visible element (new runtime_id)
                # at the same bounds during deactivate_keytips, cleanup verification refuses it.
                rebuilt_kt_root = make_shell_root(app_name="word")
                orig_rebuilt_kt = rebuilt_kt_root.on_keytips

                def _rebuilt_keytips(active):
                    if active:
                        orig_rebuilt_kt(True)
                    else:
                        orig_rebuilt_kt(False)
                        rebuilt_kt_root.kids.append(E("Pane", "F", "", rect=(22, 71, 37, 88)))

                rebuilt_kt_root.on_keytips = _rebuilt_keytips
                with self.assertRaises(cu.Refused):
                    cu._open_and_collect_shell_surface(
                        "keytips", None, rebuilt_kt_root,
                        type("U", (), {"element": lambda self, h: E._wrap(rebuilt_kt_root)})(),
                        good_win, launched,
                    )
                # If a KeyTip badge pane shares (control_type, automation_id, name) with an existing baseline pane and is
                # replaced during dismissal with a new runtime_id and shifted bounds, cleanup verification refuses it.
                rebuilt_pane_root = make_shell_root(app_name="word")
                rebuilt_pane_root.kids.append(E("Pane", "F", "", rect=(0, 0, 15, 17)))
                opened_dup_badge = [None]
                orig_pane_kt = rebuilt_pane_root.on_keytips

                def _rebuilt_shifted_pane_keytips(active):
                    if active:
                        orig_pane_kt(True)
                        opened_dup_badge[0] = E("Pane", "F", "", rect=(22, 71, 37, 88))
                        rebuilt_pane_root.kids.append(opened_dup_badge[0])
                    else:
                        orig_pane_kt(False)
                        if opened_dup_badge[0] in rebuilt_pane_root.kids:
                            rebuilt_pane_root.kids.remove(opened_dup_badge[0])
                        rebuilt_pane_root.kids.append(E("Pane", "F", "", rect=(23, 71, 38, 88)))

                rebuilt_pane_root.on_keytips = _rebuilt_shifted_pane_keytips
                with self.assertRaises(cu.Refused):
                    cu._open_and_collect_shell_surface(
                        "keytips", None, rebuilt_pane_root,
                        type("U", (), {"element": lambda self, h: E._wrap(rebuilt_pane_root)})(),
                        good_win, launched,
                    )
                # Conversely, if an unrelated baseline element (such as a status bar indicator or a persistent unnamed
                # layout Pane) is recreated or resized during KeyTip activation or dismissal while all KeyTip badges
                # close, cleanup succeeds and the baseline elements are not mistaken for surface controls.
                rebuilt_base_root = make_shell_root(app_name="word")
                status_lbl = [E("Button", "Page 1 of 9", "StatusBarPageNumber", rect=(8, 1054, 88, 1076))]
                persistent_pane = E("Pane", "", "", rect=(0, 200, 1900, 1000))
                rebuilt_base_root.kids.extend([status_lbl[0], persistent_pane])
                orig_base_kt = rebuilt_base_root.on_keytips

                def _rebuilt_baseline_on_open_and_dismiss(active):
                    if active:
                        orig_base_kt(True)
                        persistent_pane.rect = (0, 200, 1880, 1000)
                    else:
                        orig_base_kt(False)
                    if status_lbl[0] in rebuilt_base_root.kids:
                        rebuilt_base_root.kids.remove(status_lbl[0])
                    new_text = "Page 1 of 10" if active else "Page 1 of 11"
                    new_rect = (8, 1054, 96, 1076) if active else (8, 1054, 104, 1076)
                    status_lbl[0] = E("Button", new_text, "StatusBarPageNumber", rect=new_rect)
                    rebuilt_base_root.kids.append(status_lbl[0])

                rebuilt_base_root.on_keytips = _rebuilt_baseline_on_open_and_dismiss
                collected_rebuilt_base = cu._open_and_collect_shell_surface(
                    "keytips", None, rebuilt_base_root,
                    type("U", (), {"element": lambda self, h: E._wrap(rebuilt_base_root)})(),
                    good_win, launched,
                )
                self.assertGreaterEqual(len(collected_rebuilt_base), 5)
                self.assertFalse(any(e.name.startswith("Page 1 of") for e in collected_rebuilt_base))
                # An unnamed KeyTip badge Pane carrying access_key and compact badge bounds is collected (and matched by
                # _match_shell_element), and refuses if it stays visible after dismissal.
                unnamed_kt_root = make_shell_root(app_name="word")
                unnamed_badge = [None]
                orig_unnamed_kt = unnamed_kt_root.on_keytips

                def _unnamed_access_key_keytips(active):
                    if active:
                        orig_unnamed_kt(True)
                        for k in list(unnamed_kt_root.kids):
                            if k.control_type == "Pane" and k.name == "F":
                                unnamed_kt_root.kids.remove(k)
                        unnamed_badge[0] = E("Pane", "", "", key="Alt, F", rect=(22, 71, 37, 88))
                        unnamed_kt_root.kids.append(unnamed_badge[0])
                    else:
                        orig_unnamed_kt(False)
                        if unnamed_badge[0] in unnamed_kt_root.kids:
                            unnamed_kt_root.kids.remove(unnamed_badge[0])

                unnamed_kt_root.on_keytips = _unnamed_access_key_keytips
                collected_unnamed_kt = cu._open_and_collect_shell_surface(
                    "keytips", None, unnamed_kt_root,
                    type("U", (), {"element": lambda self, h: E._wrap(unnamed_kt_root)})(),
                    good_win, launched,
                )
                self.assertTrue(
                    any(e.name == "" and cu.keytip(e.access_key) == "F" for e in collected_unnamed_kt)
                )
                unnamed_stuck_root = make_shell_root(app_name="word")
                orig_unnamed_stuck_kt = unnamed_stuck_root.on_keytips

                def _unnamed_access_key_stuck(active):
                    if active:
                        orig_unnamed_stuck_kt(True)
                        unnamed_stuck_root.kids.append(E("Pane", "", "", key="Alt, F", rect=(22, 71, 37, 88)))
                    else:
                        orig_unnamed_stuck_kt(False)

                unnamed_stuck_root.on_keytips = _unnamed_access_key_stuck
                with self.assertRaises(cu.Refused):
                    cu._open_and_collect_shell_surface(
                        "keytips", None, unnamed_stuck_root,
                        type("U", (), {"element": lambda self, h: E._wrap(unnamed_stuck_root)})(),
                        good_win, launched,
                    )

                # 3. Single-app --shell --app word --merge refuses an incomplete window without publishing,
                #    and on a complete Word window refreshes Word bounds while preserving Excel bounds and custom behaviour.
                for rec in data:
                    if rec["id"] == "shell.titlebar.search":
                        rec["behaviour"] = "Custom hand-written search behaviour."
                        rec["bounds"] = {"x": 1, "y": 2, "width": 3, "height": 4}
                    elif rec["id"] == "excel.shell.qat.redo":
                        rec["bounds"] = {"x": 231, "y": 9, "width": 38, "height": 29}
                out_path.write_text(cu.render(data), encoding="utf-8")

                with contextlib.redirect_stderr(io.StringIO()):
                    rc_bad_merge = cu.main(
                        ["--shell", "--app", "word", "--merge", "--out", str(out_path)],
                        launcher=lambda a: launched,
                        uia_factory=lambda: type("U", (), {"element": lambda self, h: make_minimal_root()})(),
                        win_factory=lambda: good_win,
                    )
                self.assertEqual(rc_bad_merge, 1)

                root_instance[0] = None
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_merge = cu.main(
                        ["--shell", "--app", "word", "--merge", "--out", str(out_path)],
                        launcher=lambda a: launched,
                        uia_factory=lambda: type(
                            "U",
                            (),
                            {
                                "element": lambda self, h: E._wrap(
                                    root_instance[0]
                                    or root_instance.__setitem__(
                                        0,
                                        make_shell_root(
                                            overrides={
                                                "shell.titlebar.search": {
                                                    "x": 790, "y": 8, "width": 360, "height": 32
                                                }
                                            }
                                        ),
                                    )
                                    or root_instance[0]
                                )
                            },
                        )(),
                        win_factory=lambda: good_win,
                    )
                self.assertEqual(rc_merge, 0)
                merged = {r["id"]: r for r in json.loads(out_path.read_text(encoding="utf-8"))}
                self.assertEqual(merged["shell.titlebar.search"]["behaviour"], "Custom hand-written search behaviour.")
                self.assertEqual(
                    merged["shell.titlebar.search"]["bounds"],
                    {"x": 790, "y": 8, "width": 360, "height": 32},
                )
                self.assertEqual(merged["excel.shell.qat.redo"]["bounds"]["x"], 231)
        finally:
            cu.installed_build, cu.reference_build, cu.time.sleep = real_ib, real_rb, real_sleep


class WordRibbon(unittest.TestCase):
    def test_validate_word_ribbon_accepts_committed_inventory_and_refuses_mutations(self):
        records = json.loads((cu.INVENTORY / "word" / "ribbon.json").read_text(encoding="utf-8"))
        self.assertTrue(cu.validate_word_ribbon(records))
        self.assertEqual(sum(r["kind"] == "tab" for r in records), 11)
        self.assertGreaterEqual(sum(r["kind"] == "contextualTab" for r in records), 16)
        self.assertEqual(ci.check([str(cu.INVENTORY / "word" / "ribbon.json")], require_behaviour=True), [])

        # 1. Deleting any built-in core tab is refused.
        for tid in ("TabHome", "TabDrawInk", "TabDeveloper", "HelpTab"):
            missing_core = [r for r in records if r.get("idMso") != tid]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(missing_core)

        # 2. Deleting any contextual or mode tab (including SVG, 3D Model, Outlining, Print Preview,
        #    Background Removal, or Immersive Reader) is refused.
        for ctx_tid in (
            "TabTableToolsDesign",
            "TabHeaderAndFooterToolsDesign",
            "TabChartToolsFormatNew",
            "TabSmartArtToolsFormat",
            "TabGraphicsToolsFormat",
            "Tab3DModelToolsFormat",
            "TabOutlining",
            "TabPrintPreview",
            "TabBackgroundRemoval",
            "TabLearningTools",
        ):
            missing_ctx = [r for r in records if r.get("idMso") != ctx_tid]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(missing_ctx)

        # 3. Deleting a promoted baselineMissing built-in group or injecting a third-party Acrobat record is refused.
        for promoted in ("word.draw.drawing-tools", "word.review.onenote"):
            missing_promoted = [
                r for r in records
                if r["id"] != promoted and not str(r.get("parent", "")).startswith(promoted)
            ]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(missing_promoted)
        with_acrobat = list(records) + [{
            "id": "word.acrobat",
            "app": "word",
            "kind": "tab",
            "label": "Acrobat",
            "order": 99,
            "bounds": {"x": 10, "y": 48, "width": 50, "height": 30},
            "captureProfile": "fhd-100",
            "capturedFrom": BUILD,
            "source": f"uia:{BUILD}",
        }]
        with self.assertRaises(cu.Refused):
            cu.validate_word_ribbon(with_acrobat)

        # 4. Missing or un-normalized KeyTips on tabs, groups, controls or nested menuItems are refused.
        for target_id, bad_kt in (
            ("word.home", "Alt+H"),
            ("word.home.clipboard", None),
            ("word.home.clipboard.paste", "X"),
            ("word.home.font.text-effects-and-typography.outline.weight", None),
            ("word.mailings.write-insert-fields.rules", None),
            ("word.header-footer.close.close-header-and-footer", "X"),
        ):
            mutated = [dict(r) for r in records]
            rec = next(r for r in mutated if r["id"] == target_id)
            if bad_kt is None:
                rec.pop("keytip", None)
            else:
                rec["keytip"] = bad_kt
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(mutated)

        # 5. Removing child menuItems from required expanded menus, submenus (including underline-color and contextual
        #    arrangement/layout menus) or galleries is refused.
        for parent_id in (
            "word.home.paragraph.borders",
            "word.home.font.underline.underline-color",
            "word.home.font.text-effects-and-typography.outline",
            "word.home.font.text-effects-and-typography.outline.weight",
            "word.mailings.write-insert-fields.insert-merge-field",
            "word.mailings.write-insert-fields.rules",
            "word.mailings.finish.finish-merge",
            "word.home.styles.styles",
            "word.picture-format.arrange.bring-forward",
            "word.picture-format.arrange.group",
            "word.shape-format.arrange.group",
            "word.format.arrange.bring-forward",
            "word.format.arrange.group",
            "word.format.arrange.rotate",
            "word.smartart-design.create-graphic.layout",
            "word.format-tabsmartarttoolsformat.arrange.group",
            "word.graphics-format.arrange.bring-forward",
            "word.3d-model.arrange.group",
        ):
            unexpanded = [r for r in records if not str(r.get("parent", "")).startswith(parent_id)]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(unexpanded)

        # 6. Verify splitButton and toggleButton state rule distinction (Paste has no checked/mixed state rule;
        #    Underline and Bold describe mixed selection states; Print Layout and Track Changes explicitly state
        #    mixed state is not used) and spinner Less/More button descriptions.
        by_id = {r["id"]: r for r in records}
        self.assertNotIn("State rule:", by_id["word.home.clipboard.paste"]["behaviour"])
        self.assertIn("State rule:", by_id["word.home.font.underline"]["behaviour"])
        self.assertNotIn("mixed state is not used", by_id["word.home.font.underline"]["behaviour"])
        self.assertNotIn("mixed state is not used", by_id["word.home.font.bold"]["behaviour"])
        self.assertIn("mixed state is not used", by_id["word.view.views.print-layout"]["behaviour"])
        self.assertIn("mixed state is not used", by_id["word.review.tracking.track-changes"]["behaviour"])
        self.assertIn("mixed state is not used", by_id["word.design.document-formatting.themes"]["behaviour"])
        self.assertNotIn("multi-section or multi-object selection", by_id["word.design.document-formatting.themes"]["behaviour"])
        self.assertIn("mixed state is not used", by_id["word.table-design.table-styles.table-styles"]["behaviour"])
        self.assertIn("mixed state is not used", by_id["word.header-footer.position.header-position-from-top"]["behaviour"])
        self.assertNotIn("mixed state is not used", by_id["word.layout.page-setup.margins"]["behaviour"])
        self.assertIn("beginning of the document", by_id["word.insert.pages.cover-page.austin"]["behaviour"])
        self.assertIn("replaces the existing cover page", by_id["word.insert.pages.cover-page.austin"]["behaviour"])
        self.assertNotIn("at the active insertion point or selection", by_id["word.insert.pages.cover-page.austin"]["behaviour"])
        self.assertIn("two or more adjacent cells", by_id["word.table-layout.merge.merge-cells"]["behaviour"])
        self.assertIn(
            "disabled when the insertion point is inside a single table cell",
            by_id["word.table-layout.merge.merge-cells"]["behaviour"],
        )
        self.assertIn("Labels mail-merge main document", by_id["word.mailings.write-insert-fields.update-labels"]["behaviour"])
        self.assertIn("first label", by_id["word.mailings.write-insert-fields.update-labels"]["behaviour"])
        self.assertIn(
            "with or without an attached recipient data source",
            by_id["word.mailings.write-insert-fields.update-labels"]["behaviour"],
        )
        self.assertFalse(hasattr(cu, "synthesize_word_behaviour"))
        less_btns = [r for r in records if r.get("kind") == "control" and r.get("label") == "Less"]
        more_btns = [r for r in records if r.get("kind") == "control" and r.get("label") == "More"]
        self.assertGreater(len(less_btns), 0)
        self.assertGreater(len(more_btns), 0)
        for lb in less_btns:
            self.assertIn("Decrements (Less)", lb["behaviour"])
            self.assertNotIn("Increments (Less)", lb["behaviour"])
        for mb in more_btns:
            self.assertIn("Increments (More)", mb["behaviour"])

        # 7. Removing behaviour, enablement preconditions, gallery expand descriptions, or on/off/mixed state rules,
        #    or fabricating a checked/mixed state rule on a non-toggle splitButton, or claiming mixed formatting
        #    states on binary toggles (Print Layout, Track Changes) or document-wide galleries (Themes), or describing
        #    Less as incrementing, or claiming cover pages insert at the active insertion point is refused.
        for target_id, bad_beh in (
            ("word.table-design", "Table Design"),
            ("word.home.font.bold", "Toggles Bold on the selection. Enabled in an editable document."),
            (
                "word.home.font.bold",
                "Toggles Bold. Enabled in an editable document. State rule: on when active, off when inactive, mixed state is not used.",
            ),
            (
                "word.view.views.print-layout",
                "Toggles Print Layout. Enabled in an editable document. State rule: on when active, off when inactive, and mixed when the selection spans both formatted and unformatted content.",
            ),
            (
                "word.review.tracking.track-changes",
                "Executes Track Changes. Enabled in an editable document. State rule: on when active, off when inactive, and mixed when the selection spans mixed formatting.",
            ),
            (
                "word.design.document-formatting.themes",
                "Displays the Themes gallery via dropdown expand button (ThemesGallery). Enabled in an editable document. State rule: highlights selected (on), off when custom, and clears tile selection (mixed) when a multi-section or multi-object selection spans differing presets.",
            ),
            (
                "word.layout.page-setup.margins",
                "Displays the Margins gallery via dropdown expand button (PageMarginsGallery). Enabled in an editable document. State rule: highlights selected (on), off when custom, and mixed state is not used.",
            ),
            (
                "word.insert.pages.cover-page.austin",
                "Inserts or applies the Austin item from Cover Page (Pages group on Insert) at the active insertion point or selection. Enabled in an editable document. State rule: unselected (off), highlighted (on), and mixed state is not used.",
            ),
            (
                "word.table-layout.merge.merge-cells",
                "Invokes the Merge Cells command in the Merge group on Table Layout to apply its action to the current selection or document. Enabled when Table Layout is active for the selected object or mode in an editable document region.",
            ),
            (
                "word.mailings.write-insert-fields.update-labels",
                "Invokes the Update Labels command in the Write & Insert Fields group on Mailings to apply its action to the current selection or document. Enabled when a mail-merge main document has an attached recipient data source (such as a CSV or address list).",
            ),
            (
                "word.references.citations-bibliography.manage-sources",
                "Invokes the Manage Sources command in the Citations & Bibliography group on References to apply its action to the current selection or document. Enabled in an editable document when the current selection or view on References (Citations & Bibliography) supports the command.",
            ),
            (
                "word.home.clipboard.paste.paste-special",
                "Executes the Paste Special command from the Paste menu (Clipboard group on Home) on the active selection or document. Enabled in an editable document. State rule: on, off, mixed.",
            ),
            ("word.home.styles.styles", "Displays Styles. Enabled in an editable document. State rule: on, off, mixed."),
            ("word.home.paragraph.borders.borders-and-shading", "Opens Borders and Shading. Enabled in an editable document."),
            ("word.home.clipboard.paste", "Executes Paste. Enabled in an editable document. State rule: on, off, mixed."),
            (
                "word.print-preview.preview.magnifier",
                "Shows or hides Magnifier visual guides or non-printing formatting marks. Enabled when Print Preview is active. State rule: on, off, and mixed state is not used.",
            ),
            (
                "word.developer.controls.legacy-tools",
                "Opens the Legacy Tools palette for Legacy Forms and ActiveX controls. Enabled in an editable OpenXML document (DOCX or DOCM) when the insertion point is in a region that permits form controls. State rule: on, off, and mixed state is not used.",
            ),
            (less_btns[0]["id"], "Increments (Less) the adjacent numeric spinner measurement. Enabled in an editable document."),
        ):
            mutated_beh = [dict(r) for r in records]
            rec = next(r for r in mutated_beh if r["id"] == target_id)
            rec["behaviour"] = bad_beh
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(mutated_beh)

        # 8. Deleting any required control (such as Italic or Cut), group, or menuItem leaf (such as Keep Text Only or
        #    Austin cover page) is refused by both standalone validate_word_ribbon() and merge_word_ribbon() (both full
        #    captures and single-tab captures) before merge() can restore stale records.
        for missing_id in ("word.home.font.italic", "word.home.clipboard.cut", "word.home.font"):
            missing_recs = [dict(r) for r in records if r["id"] != missing_id and not str(r.get("parent", "")).startswith(missing_id)]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(missing_recs)
            with self.assertRaises(cu.Refused):
                cu.merge_word_ribbon(records, missing_recs, full_capture=True)

        for leaf_id in ("word.home.clipboard.paste.keep-text-only", "word.insert.pages.cover-page.austin"):
            missing_leaf = [dict(r) for r in records if r["id"] != leaf_id]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(missing_leaf)
            with self.assertRaises(cu.Refused):
                cu.merge_word_ribbon(records, missing_leaf, full_capture=True)

        # Single-tab capture (`--tab Home --merge` -> full_capture=False) preserves behaviour when complete, and
        # refuses missing controls or menu leaves within the requested tab before merging.
        fresh_home = [
            {k: v for k, v in r.items() if k != "behaviour"}
            for r in records
            if r["id"] == "word.home" or r["id"].startswith("word.home.")
        ]
        merged_home = cu.merge_word_ribbon(records, fresh_home, full_capture=False)
        self.assertEqual(len(merged_home), len(records))
        for missing_home_id in ("word.home.font.italic", "word.home.clipboard.paste.keep-text-only", "word.home.font"):
            incomplete_home = [
                r for r in fresh_home if r["id"] != missing_home_id and not str(r.get("parent", "")).startswith(missing_home_id)
            ]
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon(incomplete_home, require_behaviour=False, full_capture=False)
            with self.assertRaises(cu.Refused):
                cu.merge_word_ribbon(records, incomplete_home, full_capture=False)

        ctx_ids = set(cu.WORD_REQUIRED_CONTEXTUAL_TABS)
        core_only_fresh = [
            dict(r)
            for r in records
            if r.get("kind") != "contextualTab"
            and not any(r["id"].startswith(f"word.{slug}") for slug in ("table-design", "table-layout", "picture-format", "shape-format", "header-footer", "equation", "chart-design", "format", "smartart-design", "graphics-format", "3d-model", "outlining", "print-preview", "background-removal", "immersive-reader"))
            and r.get("idMso") not in ctx_ids
        ]
        with self.assertRaises(cu.Refused):
            cu.merge_word_ribbon(records, core_only_fresh, full_capture=True)

    def test_recursive_submenu_expansion_and_dynamic_reviewer_filtering(self):
        class SubMenu(E):
            def __init__(self, name, aid="", key="", sub_kids=()):
                super().__init__("MenuItem", name, aid, key=key, rect=(20, 120, 140, 144))
                self.open = False
                self.sub_kids = list(sub_kids)

            def expand_state(self):
                if not self.sub_kids:
                    return None
                return 1 if self.open else 0

            def expand(self):
                self.open = True

            def collapse(self):
                self.open = False

        weight_items = [SubMenu("1/2 pt", "OutlineWeight1", key="Alt, H, F T, O, W, 1")]
        outline_item = SubMenu("Outline", "TextEffectOutlineGallery", key="Alt, H, F T, O", sub_kids=[
            SubMenu("Weight", "OutlineWeightMenu", key="Alt, H, F T, O, W", sub_kids=weight_items),
        ])
        specific_people = SubMenu("Specific People", "ReviewShowMarkupSpecificPeople", key="Alt, R, M K, P", sub_kids=[
            SubMenu("All Reviewers", "ReviewAllReviewers", key="Alt, R, M K, P, A"),
            SubMenu("Jane Operator", "", key="Alt, R, M K, P, 1"),
        ])
        top_drop = SubMenu("Show Markup", "ReviewShowMarkupMenu", key="Alt, R, M K", sub_kids=[outline_item, specific_people])
        ctx = cu.Context("word", BUILD, {"ReviewShowMarkupMenu", "TextEffectOutlineGallery"}, origin=(0, 0))
        parent_rec = ctx.base(
            "word.review.markup.show-markup", "control", "Show Markup", 0, top_drop,
            parent="word.review.markup", controlType="menu", idMso="ReviewShowMarkupMenu",
        )
        active_popups = []

        def current_popups(_self, _pid):
            handles = []
            if top_drop.open:
                handles.append(101)
            if outline_item.open:
                handles.append(102)
            if outline_item.sub_kids[0].open:
                handles.append(103)
            if specific_people.open:
                handles.append(104)
            return handles

        def element_for_handle(_self, h):
            if h == 101:
                return E("Window", "Top", kids=[E("Menu", "Top", kids=top_drop.sub_kids)])
            if h == 102:
                return E("Window", "Sub1", kids=[E("Menu", "Sub1", kids=outline_item.sub_kids)])
            if h == 103:
                return E("Window", "Sub2", kids=[E("Menu", "Sub2", kids=weight_items)])
            if h == 104:
                return E("Window", "SubPeople", kids=[E("Menu", "SubPeople", kids=specific_people.sub_kids)])
            return E("Window", "Doc")

        launched = type("L", (), {"proc": type("P", (), {"pid": 1})(), "hwnd": 5, "check_alone": lambda self: None})()
        uia = type("U", (), {"element": element_for_handle})()
        win = type("W", (), {"popups": current_popups})()
        real_wait, real_sleep = cu.wait_for, cu.time.sleep
        cu.wait_for = lambda test, seconds=0, step=0: test()
        cu.time.sleep = lambda s: None
        try:
            expanded = cu.expand_all([parent_rec], None, ctx, launched, uia, win)
        finally:
            cu.wait_for, cu.time.sleep = real_wait, real_sleep
        by_id = {r["id"]: r for r in expanded}
        self.assertIn("word.review.markup.show-markup.outline", by_id)
        self.assertIn("word.review.markup.show-markup.outline.weight", by_id)
        self.assertIn("word.review.markup.show-markup.outline.weight.1-2-pt", by_id)
        self.assertEqual(by_id["word.review.markup.show-markup.outline.weight"]["keytip"], "W")
        self.assertIn("word.review.markup.show-markup.specific-people.all-reviewers", by_id)
        self.assertFalse(any("jane" in rid for rid in by_id))

        # Enabled submenu that fails to open its popup raises Refused instead of silently dropping children.
        broken_sub = SubMenu("Broken Submenu", "BrokenSubMenu", key="Alt, R, M K, B", sub_kids=[
            SubMenu("Leaf", "BrokenLeaf", key="Alt, R, M K, B, L"),
        ])
        broken_top = SubMenu("Show Markup", "ReviewShowMarkupMenu", key="Alt, R, M K", sub_kids=[broken_sub])
        broken_rec = ctx.base(
            "word.review.markup.show-markup", "control", "Show Markup", 0, broken_top,
            parent="word.review.markup", controlType="menu", idMso="ReviewShowMarkupMenu",
        )

        def broken_popups(_self, _pid):
            return [101] if broken_top.open else []

        def broken_element(_self, h):
            if h == 101:
                return E("Window", "Top", kids=[E("Menu", "Top", kids=broken_top.sub_kids)])
            return E("Window", "Doc")

        cu.wait_for = lambda test, seconds=0, step=0: test()
        cu.time.sleep = lambda s: None
        try:
            with self.assertRaises(cu.Refused):
                cu.expand_all(
                    [broken_rec], None, ctx, launched,
                    type("U", (), {"element": broken_element})(),
                    type("W", (), {"popups": broken_popups})(),
                )
        finally:
            cu.wait_for, cu.time.sleep = real_wait, real_sleep

    def test_word_contextual_tab_triggering_and_fixture_integrity(self):
        import argparse
        mem_files = {}

        class _MemPath:
            def __init__(self, p):
                self._path = str(p)
                self.name = Path(self._path).name

            def __str__(self):
                return self._path

            def __truediv__(self, other):
                return _MemPath(f"{self._path}\\{other}")

            def is_file(self):
                return self._path in mem_files

            def read_bytes(self):
                return mem_files[self._path]

            def write_bytes(self, data):
                mem_files[self._path] = bytes(data)

            def write_text(self, text, encoding="utf-8"):
                mem_files[self._path] = text.encode(encoding)

        tmp = _MemPath(r"R:\scratch\fake-ctx")
        real_cu_path = cu.Path
        cu.Path = lambda p: p if isinstance(p, _MemPath) else _MemPath(p)
        try:
            fixture_file = tmp / "word-contextual.docx"
            fixture_file.write_bytes(b"original-fixture-bytes")
            actions = []
            active_ctx_tabs = []
            invoked_buttons = []

            ctx_tab_defs = {
                "table": [("Table Design", "TabTableToolsDesign", "Alt, JT"), ("Layout", "TabTableToolsLayout", "Alt, JL")],
                "picture": [("Picture Format", "TabPictureToolsFormat", "Alt, JP")],
                "shape": [("Shape Format", "TabDrawingToolsFormat", "Alt, JD")],
                "header_footer": [("Header & Footer", "TabHeaderAndFooterToolsDesign", "Alt, JH")],
                "equation": [("Equation", "TabEquationToolsDesign", "Alt, JE")],
                "chart": [("Chart Design", "TabChartToolsDesignNew", "Alt, JC"), ("Format", "TabChartToolsFormatNew", "Alt, JA")],
                "smartart": [("SmartArt Design", "TabSmartArtToolsDesign", "Alt, JS"), ("Format", "TabSmartArtToolsFormat", "Alt, JO")],
                "smartart_multi": [("SmartArt Design", "TabSmartArtToolsDesign", "Alt, JS"), ("Format", "TabSmartArtToolsFormat", "Alt, JO")],
                "svg": [("Graphics Format", "TabGraphicsToolsFormat", "Alt, JG")],
                "model3d": [("3D Model", "Tab3DModelToolsFormat", "Alt, TI")],
                "outlining": [("Outlining", "TabOutlining", "Alt, U")],
                "print_preview": [("Print Preview", "TabPrintPreview", "Alt, P")],
                # background_removal and immersive_reader start outside their mode tabs so capture_word_contextual_tabs
                # must select Picture Format / View and invoke PictureBackgroundRemoval / ToggleLearningTools.
                "background_removal": [("Picture Format", "TabPictureToolsFormat", "Alt, JP")],
                "immersive_reader": [],
            }
            selected_tab = ["Home"]
            include_learning_tools_btn = [True]

            def word_action(_self, action, **kwargs):
                actions.append((action, kwargs))
                if action == "trigger_contextual":
                    active_ctx_tabs[:] = list(ctx_tab_defs.get(kwargs.get("target"), []))
                elif action == "close_fixture":
                    active_ctx_tabs.clear()
                return {"hwnd": 5}

            tree_cache = {}

            def make_tab_item(name, aid, kt):
                t = E("TabItem", name, aid, kt, rect=(60, 48, 130, 78))
                t.select = lambda n=name: selected_tab.__setitem__(0, n)
                return t

            def current_root(_self, _h):
                key = (selected_tab[0], tuple(active_ctx_tabs), include_learning_tools_btn[0])
                if key not in tree_cache:
                    tab_items = [
                        make_tab_item("Home", "TabHome", "Alt, H"),
                        make_tab_item("View", "TabView", "Alt, W"),
                    ] + [
                        make_tab_item(n, aid, kt) for n, aid, kt in active_ctx_tabs
                    ]
                    t_name = selected_tab[0]
                    controls = [E("Button", "Bold", "Bold", "Alt, H, 1", rect=(14, 90, 60, 160))]
                    if t_name == "Picture Format":
                        rm_btn = E("CheckBox", "Remove Background", "PictureBackgroundRemoval", "Alt, JP, B G", rect=(64, 90, 120, 160))

                        def _enter_bg_removal():
                            invoked_buttons.append("PictureBackgroundRemoval")
                            if ("Background Removal", "TabBackgroundRemoval", "Alt, B2") not in active_ctx_tabs:
                                active_ctx_tabs.append(("Background Removal", "TabBackgroundRemoval", "Alt, B2"))

                        rm_btn.toggle = _enter_bg_removal
                        controls.append(rm_btn)
                    elif t_name == "Background Removal":
                        disc_btn = E("Button", "Discard All Changes", "BackgroundRemovalClose", "Alt, B2, D", rect=(64, 90, 120, 160))

                        def _exit_bg_removal():
                            invoked_buttons.append("BackgroundRemovalClose")
                            active_ctx_tabs[:] = [t for t in active_ctx_tabs if t[1] != "TabBackgroundRemoval"]

                        disc_btn.invoke = _exit_bg_removal
                        controls.append(disc_btn)
                    elif t_name == "View" and include_learning_tools_btn[0]:
                        ir_btn = E("CheckBox", "Immersive Reader", "ToggleLearningTools", "Alt, W, L1", rect=(64, 90, 120, 160))

                        def _enter_immersive():
                            invoked_buttons.append("ToggleLearningTools")
                            if ("Immersive Reader", "TabLearningTools", "Alt, Y3") not in active_ctx_tabs:
                                active_ctx_tabs.append(("Immersive Reader", "TabLearningTools", "Alt, Y3"))

                        ir_btn.toggle = _enter_immersive
                        controls.append(ir_btn)
                    elif t_name == "Immersive Reader":
                        cls_btn = E("Button", "Close Immersive Reader", "CloseLearningTools", "Alt, Y3, C", rect=(64, 90, 120, 160))

                        def _exit_immersive():
                            invoked_buttons.append("CloseLearningTools")
                            active_ctx_tabs[:] = [t for t in active_ctx_tabs if t[1] != "TabLearningTools"]

                        cls_btn.invoke = _exit_immersive
                        controls.append(cls_btn)
                    grp = E("Group", "Tools", key="Alt, H, Z T", rect=(10, 82, 120, 174), kids=controls)
                    lower = E("Pane", "Lower Ribbon", rect=(0, 78, 1920, 178), kids=[E("Group", t_name, kids=[grp])])
                    tree_cache[key] = E("Window", "word-contextual.docx - Word", kids=[
                        E("Tab", "Ribbon Tabs", rect=(58, 48, 1908, 78), kids=tab_items),
                        lower,
                    ])
                return E._wrap(tree_cache[key])

            launched = type("L", (), {
                "hwnd": 5,
                "proc": type("P", (), {"pid": 7})(),
                "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                "language": lambda self: 1033,
                "check_alone": lambda self: None,
                "word_action": word_action,
            })()
            win = type("W", (), {
                "monitors": lambda self: [Profile.MONITOR],
                "place": lambda self, h, m: None,
                "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1),
            })()
            uia = type("U", (), {"element": current_root})()
            args = argparse.Namespace(
                app="word", tab=None, all_tabs=True, expand=False, layout="classic",
                merge=False, out=None, fixture=str(fixture_file),
            )
            real_ib, real_rb, real_sleep = cu.installed_build, cu.reference_build, cu.time.sleep
            cu.installed_build = lambda: BUILD
            cu.reference_build = lambda app="Word": BUILD
            cu.time.sleep = lambda s: None
            try:
                recs, problems, _ctx = cu.capture(args, launched, uia, win)
                self.assertEqual(problems, [])
                ctx_captured = [r["idMso"] for r in recs if r["kind"] == "contextualTab"]
                self.assertEqual(tuple(ctx_captured), cu.WORD_REQUIRED_CONTEXTUAL_TABS)
                self.assertEqual(
                    invoked_buttons,
                    ["PictureBackgroundRemoval", "BackgroundRemovalClose", "ToggleLearningTools", "CloseLearningTools"],
                )
                self.assertEqual(actions[0], ("prepare_core_tab", {"tab_name": "Home"}))
                self.assertEqual(actions[1], ("prepare_core_tab", {"tab_name": "View"}))
                self.assertEqual(actions[2], ("open_fixture", {"path": str(fixture_file)}))
                self.assertEqual(actions[-1], ("close_fixture", {}))
                # Missing ToggleLearningTools button on View is refused and still closes the fixture cleanly.
                include_learning_tools_btn[0] = False
                tree_cache.clear()
                with self.assertRaises(cu.Refused):
                    cu.capture(args, launched, uia, win)
                self.assertEqual(actions[-1], ("close_fixture", {}))
            finally:
                cu.installed_build, cu.reference_build, cu.time.sleep = real_ib, real_rb, real_sleep
            self.assertEqual(fixture_file.read_bytes(), b"original-fixture-bytes")

            # Exercise the real Launched._word_action_impl for open_fixture, close_fixture, prepare_core_tab
            # (Layout floating shapes and Mailings recipients), and inline SVG (Type 17) vs 3D model (Type 19).
            recipients_csv = tmp / "word-recipients.csv"
            recipients_csv.write_text("FirstName,LastName\nAda,Lovelace\n", encoding="utf-8")
            selected_inline = []
            selected_ranges = []
            opened_sources = []

            class FakeShape:
                def __init__(self, name):
                    self.Name = name
                    self.deleted = False

                def Select(self):
                    selected_ranges.append((self.Name,))

                def Delete(self):
                    self.deleted = True

            class FakeShapesCol:
                def __init__(self):
                    self.by_name = {}

                def __call__(self, key):
                    if isinstance(key, str) and key in self.by_name and not self.by_name[key].deleted:
                        return self.by_name[key]
                    raise KeyError(key)

                def AddShape(self, _t, _l, _top, _w, _h):
                    s = FakeShape(f"Shape{len(self.by_name) + 1}")
                    return s

                def Range(self, names):
                    for n in names:
                        if n not in self.by_name or self.by_name[n].deleted:
                            raise KeyError(n)
                    return type("R", (), {"Select": lambda _s, ns=tuple(names): selected_ranges.append(ns)})()

            class FakeInlineShape:
                def __init__(self, ish_type):
                    self.Type = ish_type

                def Select(self):
                    selected_inline.append(self.Type)

            class FakeInlineCol:
                def __init__(self, types):
                    self.items = [FakeInlineShape(t) for t in types]
                    self.Count = len(self.items)

                def Item(self, idx):
                    return self.items[idx - 1]

            clipboard_state = [[(2, "bitmap", 999)]]
            copied_texts = []
            allow_range_copy = [True]

            class FakeRange:
                def __init__(self, doc):
                    self.doc = doc

                @property
                def Text(self):
                    return self.doc.range_text

                @Text.setter
                def Text(self, val):
                    self.doc.range_text = val
                    self.doc.undo_stack.append(("text", val))

                def Copy(self):
                    copied_texts.append(self.doc.range_text)
                    clipboard_state[0] = [(13, "hglobal", self.doc.range_text.encode("utf-16-le"))]

                def Select(self):
                    pass

            class FakeDoc:
                def __init__(self, name="Document1", full_name="Document1", inline_types=()):
                    self.Name = name
                    self.FullName = full_name
                    self.Saved = True
                    self.closed = False
                    self.range_text = ""
                    self.undo_stack = []
                    self.undo_clear_count = 0
                    self.Shapes = FakeShapesCol()
                    self.InlineShapes = FakeInlineCol(inline_types)
                    self.MailMerge = type(
                        "MM",
                        (),
                        {
                            "MainDocumentType": -1,
                            "OpenDataSource": lambda _s, Name="": opened_sources.append(Name),
                        },
                    )()

                def Range(self, _s, _e):
                    if not allow_range_copy[0]:
                        return type("RgNoCopy", (), {"Select": lambda _self: None})()
                    return FakeRange(self)

                def UndoClear(self):
                    self.undo_stack.clear()
                    self.undo_clear_count += 1

                def Close(self, _save=0):
                    self.closed = True

            real_doc = FakeDoc()
            real_doc.Shapes.AddShape = lambda _t, _l, _top, _w, _h: (
                real_doc.undo_stack.append(("add_shape",)),
                real_doc.Shapes.by_name.setdefault(
                    "PrepLayoutShape1" if "PrepLayoutShape1" not in real_doc.Shapes.by_name else "PrepLayoutShape2",
                    FakeShape("PrepLayoutShape1" if "PrepLayoutShape1" not in real_doc.Shapes.by_name else "PrepLayoutShape2"),
                ),
            )[1]
            opened_fixtures = []

            class FakeDocs:
                @property
                def Count(self):
                    return 1 + sum(1 for d in opened_fixtures if not d.closed)

                def Open(self, path, ReadOnly=False):
                    d = FakeDoc(name=Path(path).name, full_name=str(path), inline_types=(17,))
                    d.read_only = ReadOnly
                    opened_fixtures.append(d)
                    return d

            real_launched = cu.Launched.__new__(cu.Launched)
            real_launched.key = "word"
            real_launched.exe = "WINWORD.EXE"
            real_launched.hwnd = 5
            real_launched.created = [real_doc]
            real_launched._created_meta = [cu.Launched._doc_meta(real_doc)]
            real_launched.proc = type("P", (), {"exited": lambda _s, _w=0: False})()
            real_launched.app = type(
                "App",
                (),
                {
                    "Documents": FakeDocs(),
                    "PrintPreview": False,
                    "ActiveWindow": type("AW", (), {"Hwnd": 5, "View": type("V", (), {"SeekView": 0, "Type": 3})()})(),
                },
            )()
            real_launched._win = type("W", (), {"top": lambda _s, h: h})()
            real_launched._clipboard_saver = lambda: list(clipboard_state[0])
            real_launched._clipboard_restorer = lambda snap: clipboard_state.__setitem__(0, list(snap))

            # Layout preparation creates and multi-selects PrepLayoutShape1 + PrepLayoutShape2; switching to Home deletes them,
            # saves the operator's original clipboard (even if it held a bitmap), seeds rich text via Range(0, 0).Copy(),
            # clears Range(0, 0).Text back to empty, clears the undo history via UndoClear(), and switching away from Home
            # restores the operator's original clipboard.
            real_launched._word_action_impl("prepare_core_tab", tab_name="Layout")
            self.assertIn(("PrepLayoutShape1", "PrepLayoutShape2"), selected_ranges)
            self.assertTrue(real_doc.Saved)
            real_launched._word_action_impl("prepare_core_tab", tab_name="Home")
            self.assertTrue(real_doc.Shapes.by_name["PrepLayoutShape1"].deleted)
            self.assertTrue(real_doc.Shapes.by_name["PrepLayoutShape2"].deleted)
            self.assertEqual(copied_texts, ["Sample"])
            self.assertEqual(real_doc.range_text, "")
            self.assertEqual(real_doc.undo_stack, [])
            self.assertGreaterEqual(real_doc.undo_clear_count, 1)
            self.assertTrue(real_doc.Saved)
            self.assertEqual(clipboard_state[0], [(13, "hglobal", "Sample".encode("utf-16-le"))])
            self.assertEqual(real_launched._saved_clipboard, [(2, "bitmap", 999)])

            # Mailings preparation restores the operator's original clipboard, attaches recipients CSV, and refuses a missing CSV.
            real_launched._word_action_impl("prepare_core_tab", tab_name="Mailings", recipients_path=str(recipients_csv))
            self.assertIsNone(real_launched._saved_clipboard)
            self.assertEqual(clipboard_state[0], [(2, "bitmap", 999)])
            self.assertEqual(opened_sources, [str(recipients_csv)])

            # If Range(0, 0) lacks Copy(), Home preparation refuses and still restores the operator's original clipboard.
            allow_range_copy[0] = False
            with self.assertRaises(cu.Refused):
                real_launched._word_action_impl("prepare_core_tab", tab_name="Home")
            self.assertIsNone(real_launched._saved_clipboard)
            self.assertEqual(clipboard_state[0], [(2, "bitmap", 999)])
            allow_range_copy[0] = True
            with self.assertRaises(cu.Refused):
                real_launched._word_action_impl(
                    "prepare_core_tab", tab_name="Mailings", recipients_path=str(tmp / "missing.csv")
                )

            # open_fixture + inline Type 17 (svg) succeeds, whereas model3d refuses when only Type 17 is present.
            real_launched._word_action_impl("open_fixture", path=str(fixture_file))
            self.assertTrue(opened_fixtures[-1].read_only)
            real_launched._word_action_impl("trigger_contextual", target="svg")
            self.assertEqual(selected_inline, [17])
            with self.assertRaises(cu.Refused):
                real_launched._word_action_impl("trigger_contextual", target="model3d")
            opened_fixtures[-1].InlineShapes = FakeInlineCol((19,))
            real_launched._word_action_impl("trigger_contextual", target="model3d")
            self.assertEqual(selected_inline, [17, 19])
            real_launched._word_action_impl("close_fixture")
            self.assertTrue(opened_fixtures[-1].closed)
            self.assertEqual(fixture_file.read_bytes(), b"original-fixture-bytes")

            # Modifying the fixture file while open is refused by close_fixture.
            real_launched._word_action_impl("open_fixture", path=str(fixture_file))
            fixture_file.write_bytes(b"tampered-bytes")
            with self.assertRaises(cu.Refused):
                real_launched._word_action_impl("close_fixture")

            # Missing fixture path is refused when open_fixture runs.
            with self.assertRaises(cu.Refused):
                real_launched._word_action_impl("open_fixture", path=str(tmp / "nonexistent.docx"))

            # CLI parser accepts --fixture.
            with self.assertRaises(SystemExit) as cm:
                cu.main(["--app", "word", "--all-tabs", "--fixture", str(fixture_file), "--help"])
            self.assertEqual(cm.exception.code, 0)
        finally:
            cu.Path = real_cu_path

    def test_word_home_clipboard_recovery_formats_and_draw_undo(self):
        import argparse
        import ctypes
        import struct

        class _METAFILEPICT(ctypes.Structure):
            _fields_ = [
                ("mm", ctypes.c_long),
                ("xExt", ctypes.c_long),
                ("yExt", ctypes.c_long),
                ("hMF", ctypes.c_void_p),
            ]

        class FakeWin32Clipboard:
            def __init__(self):
                self.formats = []
                self.data = {}
                self.hglobals = {}
                self.bitmaps = {}
                self.emfs = {}
                self.palettes = {}
                self.metafiles = {}
                self.deleted_objects = []
                self.deleted_emfs = []
                self.deleted_mfs = []
                self.freed_hglobals = []
                self.open_ok = True
                self.empty_ok = True
                self.set_ok = True
                self._next_handle = 1000
                self._buffers = {}
                self._open_hwnd = 0
                self._clipboard_owner = 0
                self.last_empty_owner = 0
                self._seq = 1
                self.window_pids = {5: 7, 50: 7}
                self.delayed_formats = set()
                self.fail_set_formats = set()
                self.synthesize_locale_on_close = False
                self.owner_hwnd_ok = True
                self.created_windows = []
                self.destroyed_windows = []

                class _Fn:
                    def __init__(self, fn):
                        self.fn = fn
                        self.restype = None
                        self.argtypes = None

                    def __call__(self, *a):
                        return self.fn(*a)

                self.user32 = type(
                    "U32",
                    (),
                    {
                        "OpenClipboard": _Fn(self._open_clipboard),
                        "CloseClipboard": _Fn(self._close_clipboard),
                        "EmptyClipboard": _Fn(self._empty_clipboard),
                        "EnumClipboardFormats": _Fn(self._enum_formats),
                        "GetClipboardData": _Fn(self._get_data),
                        "SetClipboardData": _Fn(self._set_data),
                        "GetClipboardSequenceNumber": _Fn(lambda: self._seq),
                        "GetClipboardOwner": _Fn(lambda: self._clipboard_owner),
                        "GetWindowThreadProcessId": _Fn(self._get_window_thread_pid),
                        "CopyImage": _Fn(self._copy_image),
                        "CreateWindowExW": _Fn(self._create_window),
                        "DestroyWindow": _Fn(self._destroy_window),
                    },
                )()
                self.kernel32 = type(
                    "K32",
                    (),
                    {
                        "GlobalSize": _Fn(self._global_size),
                        "GlobalLock": _Fn(self._global_lock),
                        "GlobalUnlock": _Fn(lambda _h: 1),
                        "GlobalAlloc": _Fn(self._global_alloc),
                        "GlobalFree": _Fn(self._global_free),
                    },
                )()
                self.gdi32 = type(
                    "GDI32",
                    (),
                    {
                        "CopyEnhMetaFileW": _Fn(self._copy_emf),
                        "GetPaletteEntries": _Fn(self._get_palette_entries),
                        "CreatePalette": _Fn(self._create_palette),
                        "GetMetaFileBitsEx": _Fn(self._get_mf_bits),
                        "SetMetaFileBitsEx": _Fn(self._set_mf_bits),
                        "DeleteObject": _Fn(self._delete_object),
                        "DeleteEnhMetaFile": _Fn(self._delete_emf),
                        "DeleteMetaFile": _Fn(self._delete_mf),
                    },
                )()

            def _alloc_handle(self):
                h = self._next_handle
                self._next_handle += 1
                return h

            def seed_hglobal(self, fmt, raw_bytes):
                h = self._alloc_handle()
                buf = ctypes.create_string_buffer(bytes(raw_bytes), len(raw_bytes))
                self._buffers[h] = buf
                self.hglobals[h] = len(raw_bytes)
                if fmt not in self.formats:
                    self.formats.append(fmt)
                self.data[fmt] = h
                self._seq += 1
                return h

            def seed_bitmap(self, fmt, tag):
                h = self._alloc_handle()
                self.bitmaps[h] = tag
                if fmt not in self.formats:
                    self.formats.append(fmt)
                self.data[fmt] = h
                self._seq += 1
                return h

            def seed_emf(self, fmt, tag):
                h = self._alloc_handle()
                self.emfs[h] = tag
                if fmt not in self.formats:
                    self.formats.append(fmt)
                self.data[fmt] = h
                self._seq += 1
                return h

            def seed_palette(self, entries_bytes):
                h = self._alloc_handle()
                self.palettes[h] = bytes(entries_bytes)
                if 9 not in self.formats:
                    self.formats.append(9)
                self.data[9] = h
                self._seq += 1
                return h

            def seed_mfpict(self, mm, x_ext, y_ext, mf_bytes):
                hmf = self._alloc_handle()
                self.metafiles[hmf] = bytes(mf_bytes)
                mfp = _METAFILEPICT(mm=mm, xExt=x_ext, yExt=y_ext, hMF=hmf)
                raw = ctypes.string_at(ctypes.byref(mfp), ctypes.sizeof(_METAFILEPICT))
                return self.seed_hglobal(3, raw)

            def seed_word_copy(self, text="Sample\x00", owner_hwnd=50, delayed=False):
                self._open_clipboard(owner_hwnd)
                self._empty_clipboard()
                raw = text.encode("utf-16-le") if isinstance(text, str) else bytes(text)
                h = self.seed_hglobal(13, raw)
                if delayed:
                    self.delayed_formats.add(13)
                self._close_clipboard()
                return h

            def _get_window_thread_pid(self, hwnd, pid_ptr):
                addr = hwnd.value if isinstance(hwnd, ctypes.c_void_p) else int(hwnd or 0)
                pid = self.window_pids.get(addr, 0)
                if pid_ptr:
                    ctypes.cast(pid_ptr, ctypes.POINTER(ctypes.c_ulong))[0] = pid
                return 1 if pid else 0

            def _create_window(self, *_args):
                if not self.owner_hwnd_ok:
                    return 0
                h = self._alloc_handle()
                self.created_windows.append(h)
                return h

            def _destroy_window(self, hwnd):
                addr = hwnd.value if isinstance(hwnd, ctypes.c_void_p) else int(hwnd or 0)
                self.destroyed_windows.append(addr)
                if addr and self._clipboard_owner == addr:
                    self._clipboard_owner = 0
                return 1

            def _open_clipboard(self, hwnd):
                if not self.open_ok:
                    return 0
                addr = hwnd.value if isinstance(hwnd, ctypes.c_void_p) else int(hwnd or 0)
                self._open_hwnd = addr
                return 1

            def _close_clipboard(self):
                if (
                    self.synthesize_locale_on_close
                    and self._clipboard_owner > 0
                    and any(f in self.formats for f in (1, 7, 13))
                    and 16 not in self.formats
                ):
                    self.seed_hglobal(16, b"\x09\x04\x00\x00")
                self._open_hwnd = 0
                return 1

            def _empty_clipboard(self):
                if not self.empty_ok:
                    return 0
                self._clipboard_owner = self._open_hwnd
                self.last_empty_owner = self._open_hwnd
                self.formats.clear()
                self.data.clear()
                self._seq += 1
                return 1

            def _enum_formats(self, prev):
                if prev == 0:
                    return self.formats[0] if self.formats else 0
                try:
                    idx = self.formats.index(prev)
                except ValueError:
                    return 0
                return self.formats[idx + 1] if idx + 1 < len(self.formats) else 0

            def _get_data(self, fmt):
                if fmt in self.delayed_formats:
                    self.delayed_formats.discard(fmt)
                    self._seq += 1
                return self.data.get(fmt, 0)

            def _set_data(self, fmt, h):
                if not self.set_ok or fmt in self.fail_set_formats or self._clipboard_owner <= 0:
                    return 0
                if fmt not in self.formats:
                    self.formats.append(fmt)
                self.data[fmt] = h
                self._seq += 1
                return h

            def _copy_image(self, h, _t, _w, _h_px, _flags):
                if h not in self.bitmaps:
                    return 0
                nh = self._alloc_handle()
                self.bitmaps[nh] = self.bitmaps[h]
                return nh

            def _copy_emf(self, h, _path):
                if h not in self.emfs:
                    return 0
                nh = self._alloc_handle()
                self.emfs[nh] = self.emfs[h]
                return nh

            def _get_palette_entries(self, h, _start, count, dst_ptr):
                pal = self.palettes.get(h)
                if not pal:
                    return 0
                total = len(pal) // 4
                if not dst_ptr:
                    return total
                n = min(count, total)
                ctypes.memmove(dst_ptr, pal, n * 4)
                return n

            def _create_palette(self, logpal_ptr):
                addr = logpal_ptr.value if isinstance(logpal_ptr, ctypes.c_void_p) else int(logpal_ptr or 0)
                if not addr:
                    return 0
                ver, count = struct.unpack("<HH", ctypes.string_at(addr, 4))
                if ver != 0x0300 or count <= 0:
                    return 0
                raw = ctypes.string_at(addr + 4, count * 4)
                h = self._alloc_handle()
                self.palettes[h] = raw
                return h

            def _get_mf_bits(self, hmf, size, dst_ptr):
                bits = self.metafiles.get(hmf)
                if not bits:
                    return 0
                if not dst_ptr:
                    return len(bits)
                n = min(size, len(bits))
                ctypes.memmove(dst_ptr, bits, n)
                return n

            def _set_mf_bits(self, size, src_ptr):
                if not src_ptr or size <= 0:
                    return 0
                raw = ctypes.string_at(src_ptr, size)
                hmf = self._alloc_handle()
                self.metafiles[hmf] = raw
                return hmf

            def _global_size(self, h):
                return self.hglobals.get(h, 0)

            def _global_lock(self, h):
                buf = self._buffers.get(h)
                return ctypes.addressof(buf) if buf is not None else 0

            def _global_alloc(self, _flags, size):
                h = self._alloc_handle()
                buf = ctypes.create_string_buffer(size)
                self._buffers[h] = buf
                self.hglobals[h] = size
                return h

            def _global_free(self, h):
                self.freed_hglobals.append(h)
                self._buffers.pop(h, None)
                self.hglobals.pop(h, None)
                return 0

            def _delete_object(self, h):
                self.deleted_objects.append(h)
                self.bitmaps.pop(h, None)
                self.palettes.pop(h, None)
                return 1

            def _delete_emf(self, h):
                self.deleted_emfs.append(h)
                self.emfs.pop(h, None)
                return 1

            def _delete_mf(self, h):
                self.deleted_mfs.append(h)
                self.metafiles.pop(h, None)
                return 1

        real_sleep = cu.time.sleep
        cu.time.sleep = lambda _s: None
        try:
            # 1. Native _save_clipboard and _restore_clipboard round-trip HGLOBAL, CF_BITMAP (2), CF_ENHMETAFILE (14),
            #    CF_PALETTE (9), and CF_METAFILEPICT (3), and retain _saved_clipboard across failed restoration attempts.
            fake_w32 = FakeWin32Clipboard()
            orig_text = "OperatorText\x00".encode("utf-16-le")
            orig_pal = b"\x10\x20\x30\x00\x40\x50\x60\x00"
            orig_mf = b"WMF-BINARY-PAYLOAD"
            fake_w32.seed_hglobal(13, orig_text)
            fake_w32.seed_bitmap(2, "operator-bmp")
            fake_w32.seed_emf(14, "operator-emf")
            fake_w32.seed_palette(orig_pal)
            fake_w32.seed_mfpict(8, 1200, 900, orig_mf)

            l_clip = cu.Launched.__new__(cu.Launched)
            l_clip.proc = type("P", (), {"pid": 7})()
            l_clip._clipboard_win32 = fake_w32
            l_clip._saved_clipboard = l_clip._save_clipboard()
            self.assertEqual([item[0] for item in l_clip._saved_clipboard], [13, 2, 14, 9, 3])

            # Simulate Home seeding overwriting the clipboard under Word's clipboard owner HWND (50 -> pid 7).
            fake_w32.seed_word_copy("Sample\x00", owner_hwnd=50)
            l_clip._record_seeded_clipboard_state()

            # First restoration attempt fails because another app holds the clipboard (open_ok=False):
            # _restore_saved_clipboard raises Refused and retains _saved_clipboard for retry.
            fake_w32.open_ok = False
            with self.assertRaises(cu.Refused):
                l_clip._restore_saved_clipboard()
            self.assertIsNotNone(l_clip._saved_clipboard)

            # Second restoration attempt fails when no valid owner HWND can be obtained (owner_hwnd_ok=False and hwnd=0):
            # refuses before calling OpenClipboard(0) + EmptyClipboard(), preserving _saved_clipboard.
            fake_w32.open_ok = True
            fake_w32.owner_hwnd_ok = False
            with self.assertRaises(cu.Refused):
                l_clip._restore_saved_clipboard()
            self.assertIsNotNone(l_clip._saved_clipboard)

            # Third restoration attempt fails on SetClipboardData (set_ok=False):
            # _restore_saved_clipboard raises Refused and still retains _saved_clipboard with valid handles.
            fake_w32.owner_hwnd_ok = True
            fake_w32.set_ok = False
            with self.assertRaises(cu.Refused):
                l_clip._restore_saved_clipboard()
            self.assertIsNotNone(l_clip._saved_clipboard)

            # Fourth restoration attempt succeeds once the clipboard is writable again, restoring all 5 formats
            # under a non-null owner HWND and freeing the saved snapshot's duplicate GDI handles.
            fake_w32.set_ok = True
            l_clip._restore_saved_clipboard()
            self.assertIsNone(l_clip._saved_clipboard)
            self.assertGreater(fake_w32.last_empty_owner, 0)
            self.assertEqual(fake_w32.created_windows, fake_w32.destroyed_windows)
            self.assertEqual(fake_w32.formats, [13, 2, 14, 9, 3])
            h_text = fake_w32.data[13]
            self.assertEqual(ctypes.string_at(fake_w32._global_lock(h_text), fake_w32._global_size(h_text)), orig_text)
            self.assertEqual(fake_w32.bitmaps[fake_w32.data[2]], "operator-bmp")
            self.assertEqual(fake_w32.emfs[fake_w32.data[14]], "operator-emf")
            self.assertEqual(fake_w32.palettes[fake_w32.data[9]], orig_pal)
            mfp_restored = _METAFILEPICT.from_address(fake_w32._global_lock(fake_w32.data[3]))
            self.assertEqual((mfp_restored.mm, mfp_restored.xExt, mfp_restored.yExt), (8, 1200, 900))
            self.assertEqual(fake_w32.metafiles[mfp_restored.hMF], orig_mf)
            # Also verify that calling OpenClipboard(0) + EmptyClipboard() leaves _clipboard_owner == 0 and causes SetClipboardData to fail.
            self.assertEqual(fake_w32._open_clipboard(0), 1)
            self.assertEqual(fake_w32._empty_clipboard(), 1)
            self.assertEqual(fake_w32._set_data(13, 9999), 0)
            fake_w32._close_clipboard()

            # 2a. Delayed rendering during _record_seeded_clipboard_state() advances the sequence number on the first
            #     GetClipboardData read; recording the sequence after materializing the signature restores the original snapshot.
            w32_delay = FakeWin32Clipboard()
            w32_delay.seed_hglobal(13, orig_text)
            w32_delay.seed_bitmap(2, "delayed-operator-bmp")
            l_delay = cu.Launched.__new__(cu.Launched)
            l_delay.hwnd = 5
            l_delay.proc = type("P", (), {"pid": 7})()
            l_delay._clipboard_win32 = w32_delay
            l_delay._saved_clipboard = l_delay._save_clipboard()
            w32_delay.seed_word_copy("Sample\x00", owner_hwnd=5, delayed=True)
            seq_before_peek = w32_delay._seq
            l_delay._record_seeded_clipboard_state()
            self.assertEqual(w32_delay._seq, seq_before_peek + 1)
            self.assertEqual(l_delay._seeded_clipboard_seq, seq_before_peek + 1)
            l_delay._restore_saved_clipboard()
            self.assertIsNone(l_delay._saved_clipboard)
            h_delay_text = w32_delay.data[13]
            self.assertEqual(
                ctypes.string_at(w32_delay._global_lock(h_delay_text), w32_delay._global_size(h_delay_text)),
                orig_text,
            )
            self.assertEqual(w32_delay.bitmaps[w32_delay.data[2]], "delayed-operator-bmp")

            # 2a-ii. Padded HGLOBAL allocation (GlobalSize larger than null-terminated string length, e.g. trailing
            #        zero or slack bytes after the UTF-16LE null terminator) is parsed up to its null terminator and
            #        restores both the original operator text and bitmap.
            w32_pad = FakeWin32Clipboard()
            w32_pad.seed_hglobal(13, orig_text)
            w32_pad.seed_bitmap(2, "padded-operator-bmp")
            l_pad = cu.Launched.__new__(cu.Launched)
            l_pad.hwnd = 5
            l_pad.proc = type("P", (), {"pid": 7})()
            l_pad._clipboard_win32 = w32_pad
            l_pad._saved_clipboard = l_pad._save_clipboard()
            w32_pad.seed_word_copy("Sample\x00".encode("utf-16-le") + b"\x00\x00\xaa\xbb", owner_hwnd=5)
            l_pad._record_seeded_clipboard_state()
            self.assertFalse(l_pad._clipboard_externally_modified)
            l_pad._restore_saved_clipboard()
            self.assertIsNone(l_pad._saved_clipboard)
            h_pad_text = w32_pad.data[13]
            self.assertEqual(
                ctypes.string_at(w32_pad._global_lock(h_pad_text), w32_pad._global_size(h_pad_text)),
                orig_text,
            )
            self.assertEqual(w32_pad.bitmaps[w32_pad.data[2]], "padded-operator-bmp")

            # 2a-iii. Partial restoration failure after restoring CF_TEXT (1) and before restoring CF_BITMAP (2) and
            #         CF_LOCALE (16), where CloseClipboard() synthesizes CF_LOCALE (16) and advances the sequence number:
            #         the next retry recognizes its own close-time synthesis and restores [1, 2, 16].
            w32_synth = FakeWin32Clipboard()
            w32_synth.synthesize_locale_on_close = True
            ansi_orig = b"OperatorAnsi\x00"
            locale_orig = b"\x09\x08\x00\x00"
            w32_synth.seed_hglobal(1, ansi_orig)
            w32_synth.seed_bitmap(2, "synth-operator-bmp")
            w32_synth.seed_hglobal(16, locale_orig)
            l_synth = cu.Launched.__new__(cu.Launched)
            l_synth.proc = type("P", (), {"pid": 7})()
            l_synth._clipboard_win32 = w32_synth
            l_synth._saved_clipboard = l_synth._save_clipboard()
            w32_synth.seed_word_copy("Sample\x00", owner_hwnd=50)
            l_synth._record_seeded_clipboard_state()
            # First restoration attempt writes CF_TEXT (1), fails on CF_BITMAP (2), and CloseClipboard() synthesizes CF_LOCALE (16).
            w32_synth.fail_set_formats.add(2)
            with self.assertRaises(cu.Refused):
                l_synth._restore_saved_clipboard()
            self.assertIsNotNone(l_synth._saved_clipboard)
            self.assertEqual(w32_synth.formats, [1, 16])
            # Intervening attempt fails on OpenClipboard (clipboard locked by another window) and must not destroy
            # the retained recovery owner window.
            w32_synth.open_ok = False
            with self.assertRaises(cu.Refused):
                l_synth._restore_saved_clipboard()
            self.assertIsNotNone(l_synth._saved_clipboard)
            self.assertGreater(w32_synth._clipboard_owner, 0)
            # Intervening attempt fails on EmptyClipboard and also preserves the retained recovery owner window.
            w32_synth.open_ok = True
            w32_synth.empty_ok = False
            with self.assertRaises(cu.Refused):
                l_synth._restore_saved_clipboard()
            self.assertIsNotNone(l_synth._saved_clipboard)
            self.assertGreater(w32_synth._clipboard_owner, 0)
            # Final restoration attempt succeeds and restores [1, 2, 16] with original bitmap and locale.
            w32_synth.empty_ok = True
            w32_synth.fail_set_formats.clear()
            l_synth._restore_saved_clipboard()
            self.assertIsNone(l_synth._saved_clipboard)
            self.assertEqual(w32_synth.formats, [1, 2, 16])
            self.assertEqual(w32_synth.bitmaps[w32_synth.data[2]], "synth-operator-bmp")
            h_loc = w32_synth.data[16]
            self.assertEqual(ctypes.string_at(w32_synth._global_lock(h_loc), w32_synth._global_size(h_loc)), locale_orig)
            self.assertEqual(w32_synth.created_windows, w32_synth.destroyed_windows)

            # 2b. If an external application modifies the clipboard BEFORE _record_seeded_clipboard_state() acquires it
            #     (either with new content or with the same text from a foreign/unowned window), _record_seeded_clipboard_state
            #     refuses to accept it as the restoration baseline and _restore_saved_clipboard preserves the external content.
            for ext_hwnd, ext_payload, ext_bmp in (
                (999, "NEW_EXTERNAL\x00".encode("utf-16-le"), "ext-pre-bmp-1"),
                (0, "NEW_EXTERNAL\x00".encode("utf-16-le"), "ext-pre-bmp-2"),
                (999, "Sample\x00".encode("utf-16-le"), "ext-same-text-foreign-owner"),
                (0, "Sample\x00".encode("utf-16-le"), "ext-same-text-no-owner"),
            ):
                w32_pre = FakeWin32Clipboard()
                w32_pre.seed_hglobal(13, orig_text)
                w32_pre.seed_bitmap(2, "old-pre-bmp")
                l_pre = cu.Launched.__new__(cu.Launched)
                l_pre.hwnd = 5
                l_pre.proc = type("P", (), {"pid": 7})()
                l_pre._clipboard_win32 = w32_pre
                l_pre._saved_clipboard = l_pre._save_clipboard()
                w32_pre.seed_word_copy("Sample\x00", owner_hwnd=5)
                # External app replaces clipboard before _record_seeded_clipboard_state() runs.
                w32_pre._open_clipboard(ext_hwnd)
                w32_pre._empty_clipboard()
                w32_pre.seed_hglobal(13, ext_payload)
                w32_pre.seed_bitmap(2, ext_bmp)
                w32_pre._close_clipboard()
                l_pre._record_seeded_clipboard_state()
                self.assertTrue(l_pre._clipboard_externally_modified)
                l_pre._restore_saved_clipboard()
                self.assertIsNone(l_pre._saved_clipboard)
                self.assertEqual(len(w32_pre.deleted_objects), 1)
                h_pre_text = w32_pre.data[13]
                self.assertEqual(
                    ctypes.string_at(w32_pre._global_lock(h_pre_text), w32_pre._global_size(h_pre_text)),
                    ext_payload,
                )
                self.assertEqual(w32_pre.bitmaps[w32_pre.data[2]], ext_bmp)

            # 2c. If another application modifies the clipboard AFTER _record_seeded_clipboard_state,
            #     _restore_saved_clipboard preserves the newer external clipboard content,
            #     frees the saved snapshot's duplicate GDI handles, and clears _saved_clipboard.
            w32_ext = FakeWin32Clipboard()
            w32_ext.seed_hglobal(13, orig_text)
            w32_ext.seed_bitmap(2, "old-operator-bmp")
            l_ext = cu.Launched.__new__(cu.Launched)
            l_ext.hwnd = 5
            l_ext.proc = type("P", (), {"pid": 7})()
            l_ext._clipboard_win32 = w32_ext
            l_ext._saved_clipboard = l_ext._save_clipboard()
            w32_ext.seed_word_copy("Sample\x00", owner_hwnd=5)
            l_ext._record_seeded_clipboard_state()
            # External app copies new text and a new bitmap during the capture window.
            newer_text = "NewerExternalCopy\x00".encode("utf-16-le")
            w32_ext._empty_clipboard()
            w32_ext.seed_hglobal(13, newer_text)
            w32_ext.seed_bitmap(2, "newer-external-bmp")
            l_ext._restore_saved_clipboard()
            self.assertIsNone(l_ext._saved_clipboard)
            self.assertEqual(len(w32_ext.deleted_objects), 1)
            h_ext_text = w32_ext.data[13]
            self.assertEqual(ctypes.string_at(w32_ext._global_lock(h_ext_text), w32_ext._global_size(h_ext_text)), newer_text)
            self.assertEqual(w32_ext.bitmaps[w32_ext.data[2]], "newer-external-bmp")

            # 3. Unsupported private (0x0200), owner-display (0x0080), GDI (0x0300), or null-handle formats
            #    cause _save_clipboard to refuse before Home preparation modifies the clipboard.
            for bad_fmt in (0x0200, 0x0080, 0x0300):
                w32_bad = FakeWin32Clipboard()
                w32_bad.seed_bitmap(2, "bmp-before-bad")
                w32_bad.formats.append(bad_fmt)
                w32_bad.data[bad_fmt] = 777
                l_bad = cu.Launched.__new__(cu.Launched)
                l_bad._clipboard_win32 = w32_bad
                with self.assertRaises(cu.Refused):
                    l_bad._save_clipboard()
                # Partial duplicate bitmap handle was cleaned up on refusal.
                self.assertEqual(len(w32_bad.deleted_objects), 1)

            # 3. Home-to-Draw sequence: prepare_core_tab("Home") clears undo history via UndoClear() so subsequent
            #    Draw tab capture observes "Can't Undo" (word.draw.undo.can-t-undo) rather than an enabled Undo command.
            w32_seq = FakeWin32Clipboard()
            w32_seq.seed_hglobal(13, orig_text)

            class SeqRange:
                def __init__(self, doc):
                    self.doc = doc

                @property
                def Text(self):
                    return self.doc.text

                @Text.setter
                def Text(self, val):
                    self.doc.text = val
                    self.doc.undo_stack.append(val)

                def Copy(self):
                    w32_seq.seed_word_copy(self.doc.text + "\x00", owner_hwnd=5)

                def Select(self):
                    pass

            class SeqDoc:
                def __init__(self):
                    self.Name = "Document1"
                    self.FullName = "Document1"
                    self.Saved = True
                    self.closed = False
                    self.text = ""
                    self.undo_stack = []
                    self.Shapes = None

                def Range(self, _s, _e):
                    return SeqRange(self)

                def UndoClear(self):
                    self.undo_stack.clear()

            seq_doc = SeqDoc()
            seq_launched = cu.Launched.__new__(cu.Launched)
            seq_launched.key = "word"
            seq_launched.exe = "WINWORD.EXE"
            seq_launched.hwnd = 5
            seq_launched.created = [seq_doc]
            seq_launched._created_meta = [cu.Launched._doc_meta(seq_doc)]
            seq_launched.proc = type("P", (), {"pid": 7, "exited": lambda _s, _w=0: False})()
            seq_launched.app = type(
                "App",
                (),
                {
                    "Build": "16.0.20625",
                    "Version": "16.0",
                    "Documents": type("Docs", (), {"Count": 1})(),
                    "ActiveWindow": type("AW", (), {"Hwnd": 5})(),
                },
            )()
            seq_launched._win = type("W", (), {"top": lambda _s, h: h})()
            seq_launched._clipboard_win32 = w32_seq
            seq_launched.language = lambda: 1033

            active_core_tab = ["Home"]
            tree_cache = {}

            def make_core_tab(name, aid, kt):
                t = E("TabItem", name, aid, kt, rect=(60, 48, 130, 78))
                t.select = lambda n=name: active_core_tab.__setitem__(0, n)
                return t

            def seq_root(_self, _h):
                undo_lbl = "Undo Typing" if seq_doc.undo_stack else "Can't Undo"
                key = (active_core_tab[0], undo_lbl)
                if key not in tree_cache:
                    tabs = [
                        make_core_tab("Home", "TabHome", "Alt, H"),
                        make_core_tab("Draw", "TabDrawInk", "Alt, JI"),
                    ]
                    if active_core_tab[0] == "Home":
                        grp = E(
                            "Group",
                            "Clipboard",
                            key="Alt, H, Z C",
                            rect=(10, 82, 120, 174),
                            kids=[E("Button", "Paste", "Paste", "Alt, H, V", rect=(14, 90, 60, 160))],
                        )
                    else:
                        grp = E(
                            "Group",
                            "Undo",
                            key="Alt, JI, Z U",
                            rect=(10, 82, 120, 174),
                            kids=[E("Button", undo_lbl, "Undo", "Alt, JI, Z", rect=(14, 90, 60, 160))],
                        )
                    lower = E(
                        "Pane",
                        "Lower Ribbon",
                        rect=(0, 78, 1920, 178),
                        kids=[E("Group", active_core_tab[0], kids=[grp])],
                    )
                    tree_cache[key] = E(
                        "Window",
                        "Document1 - Word",
                        kids=[E("Tab", "Ribbon Tabs", rect=(58, 48, 1908, 78), kids=tabs), lower],
                    )
                return E._wrap(tree_cache[key])

            win = type(
                "W",
                (),
                {
                    "monitors": lambda self: [Profile.MONITOR],
                    "place": lambda self, h, m: None,
                    "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1),
                },
            )()
            uia = type("U", (), {"element": seq_root})()
            real_ib, real_rb = cu.installed_build, cu.reference_build
            cu.installed_build = lambda: BUILD
            cu.reference_build = lambda app="Word": BUILD
            try:
                for tab_arg in ("Home", "Draw"):
                    args = argparse.Namespace(
                        app="word", tab=tab_arg, all_tabs=False, expand=False, layout="classic",
                        merge=False, out=None, fixture=None,
                    )
                    recs, _probs, _ctx = cu.capture(args, seq_launched, uia, win)
                    if tab_arg == "Draw":
                        draw_ids = {r["id"] for r in recs}
                        self.assertIn("word.draw.undo.can-t-undo", draw_ids)
                self.assertEqual(seq_doc.undo_stack, [])
                self.assertIsNone(seq_launched._saved_clipboard)
                h_restored = w32_seq.data[13]
                self.assertEqual(
                    ctypes.string_at(w32_seq._global_lock(h_restored), w32_seq._global_size(h_restored)),
                    orig_text,
                )

                # If UndoClear is missing from the document, Home and Draw preparation refuse and restore the clipboard.
                delattr(SeqDoc, "UndoClear")
                with self.assertRaises(cu.Refused):
                    seq_launched._word_action_impl("prepare_core_tab", tab_name="Home")
                self.assertIsNone(seq_launched._saved_clipboard)
                with self.assertRaises(cu.Refused):
                    seq_launched._word_action_impl("prepare_core_tab", tab_name="Draw")
            finally:
                cu.installed_build, cu.reference_build = real_ib, real_rb
        finally:
            cu.time.sleep = real_sleep


class FakeWordBackstage:
    """A Word window whose File tab opens a Backstage view (D02 T01 §6). `pages` maps a page's label to the children
    its content group shows, or to None for a page that never loads. Records every entry pressed."""

    def __init__(self, pages, actions=("Save", "Close", "Options")):
        self.pages, self.pressed, self.view, self.shown = pages, [], None, {}
        self.file = self.button("File Tab", "FileTabButton", self.open)
        self.root = E("Window", "Document1 - Word", kids=[self.file])
        names = ["Back", *pages, *actions, "Save as Adobe PDF"]
        self.nav = E("List", "", "NavBarMenu", kids=[self.entry(name) for name in names])

    def button(self, name, aid, on_press):
        el = E("Button", name, aid)
        el.invoke = on_press
        el.expand_state = lambda: None
        return el

    def entry(self, name):
        el = E("ListItem", name, "FileTabButton" if name == "Back" else "")
        el.expand_state = lambda: None

        def press():
            self.pressed.append(name)
            self.shown[name] = self.shown.get(name, 0) + 1
            if name in self.pages and callable(self.pages[name]):  # a page that differs from showing to showing
                self.view.kids = [E("Group", name, kids=self.pages[name](self.shown[name]))]
            elif name in self.pages and self.pages[name] is not None:
                self.view.kids = [E("Group", name, kids=self.pages[name])]
            elif name in self.pages:
                self.view.kids = [E("Group", name, kids=[E("Group", "Loading services...", kids=[E("Text", "Loading...")])])]
            elif name == "Back":
                self.close()
        el.activate = press
        return el

    def open(self):
        self.view = E("Pane", "Backstage view", "BackstageView", kids=[])
        self.root.kids = [self.file, self.nav, self.view]

    def close(self):
        self.view = None
        self.root.kids = [self.file]


def menu(name, *items):
    """A menu button that opens to its items, as Word's Backstage menus do (their items are its own children)."""
    el = E("MenuItem", name)
    state = {"open": False}
    el.expand_state = lambda: 1 if state["open"] else 0

    def expand():
        state["open"] = True
        el.kids = [E("Menu", name, kids=[E("Group", "", kids=[E("MenuItem", i) for i in items])])]

    def collapse():
        state["open"] = False
        el.kids = []
    el.expand, el.collapse = expand, collapse
    return el


def filling(el, steps):
    """Make `el` show `steps[i]` (a list of children) on its i-th read, the last one from then on; or `steps(i)` when
    it is a function, for a view that never stops changing."""
    reads = {"n": 0}

    def children():
        reads["n"] += 1
        shown = steps(reads["n"]) if callable(steps) else steps[min(reads["n"], len(steps)) - 1]
        return (E._wrap(k) for k in shown)
    el.children = children
    return el


def slow_menu(name, *steps):
    """A menu button whose opened menu shows `steps[i]` (item names) on its i-th read: one still filling."""
    el = E("MenuItem", name)
    state = {"open": False}
    el.expand_state = lambda: 1 if state["open"] else 0

    def expand():
        state["open"] = True
        filling(el, steps[0] if callable(steps[0]) else [[E("MenuItem", i) for i in step] for step in steps])

    def collapse():
        state["open"] = False
        el.children = lambda: iter(())
    el.expand, el.collapse = expand, collapse
    return el


class SlowClose(unittest.TestCase):
    """D02 T01 §6: Word can take longer than the close's wait to quit after a Backstage session."""

    def launched(self, exits):
        inst = cu.Launched.__new__(cu.Launched)
        inst.owned, inst.exe, inst._apartment = True, "WINWORD.EXE", None
        calls = []

        class Proc:
            def exited(self, seconds):
                calls.append(seconds)
                return exits

            def close(self):
                calls.append("closed")
        inst.proc = Proc()

        def timed_out(fn, timeout=None):
            raise TimeoutError
        inst._call_com = timed_out
        return inst, calls

    def test_a_close_that_ran_out_of_time_but_whose_process_left_is_a_close(self):
        inst, calls = self.launched(exits=True)
        self.assertIsNone(inst.close())
        self.assertEqual(calls, [cu.CLOSE_GRACE_SECONDS, "closed"])

    def test_a_process_that_stays_after_the_grace_is_still_refused(self):
        inst, calls = self.launched(exits=False)
        with self.assertRaises(cu.Refused) as ctx:
            inst.close()
        self.assertIn("did not respond while closing", str(ctx.exception))
        self.assertEqual(calls, [cu.CLOSE_GRACE_SECONDS, "closed"])


class WordBackstage(unittest.TestCase):
    """The --backstage capture against a fake Word (D02 T01 §6)."""

    def run_capture(self, word, ready=0.3, never_saved=None, identifiers=(), sleep=None):
        uia = type("U", (), {"element": lambda self, h: word.root})()

        class W:
            def dismiss_surface(self, hwnd, element):
                word.close()
        members = {"hwnd": 5, "check_alone": lambda self: None}
        if never_saved is not None:
            members["word_action"] = lambda self, action: {"hwnd": 5, "new": never_saved}
        launched = type("L", (), members)()
        ctx = cu.Context("word", BUILD, set())
        real_sleep, cu.time.sleep = cu.time.sleep, sleep or (lambda s: None)
        try:
            return cu.capture_word_backstage(launched, uia, W(), ctx, set(identifiers), ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def test_pages_are_walked_and_actions_recorded_but_never_pressed(self):
        word = FakeWordBackstage({
            "Info": [E("Group", "Protect Document", "GroupPermissions", kids=[menu("Protect Document", "Mark as Final")])],
            "Print": [E("Group", "Print", kids=[E("Button", "Print"), E("Spinner", "Copies")])]})
        records, ctx = self.run_capture(word)
        # no action, no Back, no add-in entry was pressed; each page was left for another and shown again, since
        # the first showing of a page can give a control the page's access key in place of its own (D02 T01 §36)
        self.assertEqual(word.pressed, ["Info", "Print", "Info", "Print", "Info", "Print"])
        by_id = {r["id"]: r for r in records}
        for rid in ("word.backstage.save", "word.backstage.close", "word.backstage.options"):
            self.assertEqual((by_id[rid]["kind"], by_id[rid]["controlType"]), ("control", "button"))
        self.assertEqual(by_id["word.backstage.info"]["kind"], "backstagePage")
        self.assertEqual(by_id["word.backstage.info"]["idMso"], "TabInfo")
        self.assertIn("word.backstage.info.protect-document.protect-document.mark-as-final", by_id)
        self.assertIn("word.backstage.print.print.copies", by_id)
        self.assertNotIn("Adobe", json.dumps(records))
        self.assertIsNone(word.view)  # Backstage was left

    def test_a_menu_still_filling_is_read_until_it_settles(self):
        word = FakeWordBackstage({"Print": [slow_menu("Margins", ["Normal"], ["Normal", "Wide"],
                                                      ["Normal", "Wide", "Custom Margins"])]})
        records, _ = self.run_capture(word)
        items = [r["label"] for r in records if r.get("parent") == "word.backstage.print.margins"]
        self.assertEqual(items, ["Normal", "Wide", "Custom Margins"])
        self.assertEqual(next(r for r in records if r["id"] == "word.backstage.print.margins")["itemCount"], 3)

    def test_a_menu_that_never_settles_fails_the_capture(self):
        word = FakeWordBackstage({"Print": [slow_menu("Margins", lambda n: [E("MenuItem", f"Choice {n}")])]})
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("'Margins' on the Backstage page 'Print' did not open", str(ctx.exception))
        self.assertIn("its items did not settle", str(ctx.exception))
        self.assertIsNone(word.view)

    def test_a_page_that_fills_in_two_steps_is_recorded_in_full(self):
        word = FakeWordBackstage({"Info": []})
        press = word.nav.kids[1].activate

        def fill():
            press()
            filling(word.view.kids[0], [[E("Button", "Version History")]] * 3 +
                    [[E("Button", "Version History"), E("Button", "Manage Document")]])
        word.nav.kids[1].activate = fill
        records, _ = self.run_capture(word)
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.backstage.info"],
                         ["Version History", "Manage Document"])

    def test_a_page_that_keeps_changing_fails_and_the_committed_file_is_kept(self):
        word = FakeWordBackstage({"Info": []})
        press = word.nav.kids[1].activate

        def churn():
            press()
            filling(word.view.kids[0], lambda n: [E("Button", f"Entry {n}")])
        word.nav.kids[1].activate = churn
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage.json"
            out.write_text("[]\n", encoding="utf-8")
            before = out.read_bytes()
            launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
            real, cu.capture = cu.capture, lambda *a: self.run_capture(word)
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                    code = cu.main(["--app", "word", "--backstage", "--merge", "--out", str(out)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real
            self.assertNotEqual(code, 0)
            self.assertIn("the Backstage page 'Info' did not load and settle", err.getvalue())
            self.assertEqual(out.read_bytes(), before)

    def share(self, email_panel):
        """A Share page whose first task is selected and shows its panel, and whose Email task shows `email_panel`."""
        people = E("TabItem", "Share with People")
        people.selected = True
        email = E("TabItem", "Email")
        tasks = E("Group", "Share", "GroupShare", kids=[E("Menu", "Share", kids=[E("Group", "", kids=[people, email])])])
        word = FakeWordBackstage({"Share": [tasks, E("Group", "Share with People", kids=[E("Button", "Save to Cloud")])]})

        def choose_email():
            word.pressed.append("Email")
            if email_panel:
                word.view.kids[0].kids = [tasks, email_panel]
        email.activate = choose_email
        return word

    def test_a_task_selected_already_is_its_pages_and_every_other_task_records_its_panel(self):
        word = self.share(E("Group", "Email", kids=[E("Button", "Send as PDF")]))
        records, ctx = self.run_capture(word, identifiers={"GroupShare"})
        ids = {r["id"] for r in records}
        self.assertIn("word.backstage.share.share-with-people.save-to-cloud", ids)
        self.assertIn("word.backstage.share.share.email.email.send-as-pdf", ids)
        self.assertNotIn("Share with People", word.pressed)
        self.assertIn("'Share with People' task on 'Share' was selected already", "\n".join(ctx.notes))

    def test_a_task_whose_panel_never_appears_fails_the_capture(self):
        word = self.share(None)
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word, identifiers={"GroupShare"})
        self.assertIn("the 'Email' task on 'Share' showed no panel that loaded and settled", str(ctx.exception))
        self.assertIsNone(word.view)

    def test_save_on_a_document_never_saved_is_the_save_as_page_it_shows(self):
        pages = {"Save As": [E("Group", "Pick a Folder", kids=[E("Button", "Save")])]}
        word = FakeWordBackstage(pages)
        shown = word.entry("Save")
        old = shown.activate

        def save():
            old()
            word.view.kids = [E("Group", "Save As", kids=pages["Save As"])]
        shown.activate = save
        word.nav.kids = [shown if k.name == "Save" else k for k in word.nav.kids]
        records, _ = self.run_capture(word, never_saved=True)
        save_rec = next(r for r in records if r["id"] == "word.backstage.save")
        self.assertEqual((save_rec["kind"], save_rec["target"]), ("backstagePage", "word.backstage.save-as"))
        self.assertIn("Save", word.pressed)

    def test_save_on_a_saved_document_is_an_action_and_never_pressed(self):
        word = FakeWordBackstage({"Info": [E("Button", "Version History")]})
        records, _ = self.run_capture(word, never_saved=False)
        save_rec = next(r for r in records if r["id"] == "word.backstage.save")
        self.assertEqual(save_rec["kind"], "control")
        self.assertNotIn("Save", word.pressed)

    def test_a_page_that_never_loads_fails_naming_it_and_leaves_backstage(self):
        word = FakeWordBackstage({"Info": None})
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("the Backstage page 'Info' did not load", str(ctx.exception))
        self.assertIsNone(word.view)

    def test_a_failure_on_the_third_page_after_two_good_ones_names_that_page(self):
        good = [E("Group", "Print", kids=[E("Button", "Print")])]
        word = FakeWordBackstage({"Home": good, "Info": good, "Print": None})
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("'Print'", str(ctx.exception))
        self.assertEqual(word.pressed, ["Home", "Info", "Home", "Info", "Home", "Info", "Print"])
        self.assertIsNone(word.view)

    def test_a_page_is_read_from_a_showing_whose_access_keys_the_one_before_it_gave(self):
        # D02 T01 §36: the first time Word shows a page in a session, a control can answer with the page's access
        # key in place of its own. What is recorded is what two showings in a row agree on.
        def print_page(shown):
            key = "Alt, F, P" if shown == 1 else "Alt, F, P, R"
            return [E("Group", "Print", kids=[E("Button", "Print", key="Alt, F, P, P"),
                                              E("Hyperlink", "Printer Properties", key=key)])]
        info = [E("Group", "Protect Document", kids=[E("Button", "Protect", key="Alt, F, I, P")])]
        home = [E("Group", "New", kids=[E("Button", "Blank document", key="Alt, F, H, B")])]
        word = FakeWordBackstage({"Home": home, "Info": info, "Print": print_page})
        records, _ = self.run_capture(word)
        by_label = {r["label"]: r for r in records}
        self.assertEqual(by_label["Printer Properties"]["keytip"], "R")
        # Print's first showing gave the page's key, its second and third agreed: it was shown three times, each
        # time after going to another page (Home), and the other pages twice
        self.assertEqual(word.pressed, ["Home", "Info", "Home", "Info", "Home", "Info",
                                        "Print", "Home", "Print", "Home", "Print"])
        # a page whose keys never come to rest is refused, naming it, and Backstage is left
        turn = {"n": 0}

        def restless(shown):
            turn["n"] += 1
            return [E("Group", "Print", kids=[E("Button", "Print", key=f"Alt, F, P, {turn['n']}")])]
        word = FakeWordBackstage({"Info": info, "Print": restless})
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("the Backstage page 'Print' was not the same at two showings in a row in 4; nothing is "
                      "published", str(ctx.exception))
        self.assertIsNone(word.view)
        # part of a page can arrive after it is shown (what Inspect Document found, on Info): the page is read only
        # once two looks a quiet time apart agree, so what arrived late is recorded
        late = E("Group", "Inspect Document")
        filling(late, [[E("Button", "Check for Issues")],
                       [E("Button", "Check for Issues"), E("Button", "Allow this information to be saved")]])
        word = FakeWordBackstage({"Home": home, "Info": [late]})
        records, _ = self.run_capture(word)
        self.assertIn("Allow this information to be saved", [r["label"] for r in records])
        # and when that part arrives late at every showing, a second and more after the page has stopped loading,
        # only the quiet time between two looks can see it: two showings read too early would agree without it
        clock = {"t": 0.0}

        def slow_info(shown):
            born, group = clock["t"], E("Group", "Inspect Document")
            first, second = E("Button", "Check for Issues"), E("Button", "Allow this information to be saved")
            group.children = lambda: (E._wrap(k) for k in ([first] if clock["t"] - born < 1.0 else [first, second]))
            return [group]
        word = FakeWordBackstage({"Home": home, "Info": slow_info})
        records, _ = self.run_capture(word, sleep=lambda s: clock.__setitem__("t", clock["t"] + s))
        self.assertIn("Allow this information to be saved", [r["label"] for r in records])
        self.assertGreaterEqual(cu.BACKSTAGE_QUIET_SECONDS, 1.0)
        # a document whose Backstage has one page only has no other page to go to: it is read as it stands
        word = FakeWordBackstage({"Info": info})
        self.run_capture(word)
        self.assertEqual(word.pressed, ["Info"])

    def test_a_menu_that_will_not_open_fails_the_capture(self):
        broken = menu("Protect Document", "Mark as Final")

        def fails():
            raise RuntimeError("element not available")
        broken.expand = fails
        word = FakeWordBackstage({"Info": [E("Group", "Protect Document", kids=[broken])]})
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("'Protect Document' on the Backstage page 'Info' did not open", str(ctx.exception))
        self.assertIsNone(word.view)

    def test_only_a_backstage_page_may_target_a_page(self):
        records = json.loads((cu.INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))
        shortcut = {"id": "word.shortcut.x", "app": "word", "kind": "shortcut", "label": "x", "shortcut": "Ctrl+Q",
                    "target": "word.backstage.save-as"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            path.write_text(json.dumps(records + [shortcut]), encoding="utf-8")
            problems = "\n".join(ci.check([str(path)], inventory=Path(tmp)))
        self.assertIn("target word.backstage.save-as is a backstagePage, not a command or control", problems)
        self.assertEqual(problems.count("not a command or control"), 1)  # Save's own target is allowed

    def test_the_backstage_checkpoint_requires_behaviour_without_the_flag(self):
        records = json.loads((cu.INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))
        stripped = [{k: v for k, v in r.items() if k != "behaviour"} for r in records]
        problems = ci.check_word_backstage("backstage.json", stripped, True)
        self.assertTrue(problems and "has no behaviour" in problems[0], problems)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backstage.json"
            path.write_text(json.dumps(stripped), encoding="utf-8")
            out = io.StringIO()
            with unittest.mock.patch.object(ci, "is_word_backstage", return_value=True), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = ci.main([str(path)])  # the ordinary checkpoint, no --require-behaviour
            self.assertNotEqual(code, 0)
            self.assertIn("has no behaviour", out.getvalue())

    def test_a_file_tab_that_opens_nothing_is_refused(self):
        word = FakeWordBackstage({"Info": []})
        word.file.invoke = lambda: None  # pressed, but no Backstage appears
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("the Backstage navigation list did not appear", str(ctx.exception))

    def test_a_failed_capture_publishes_nothing_and_closes_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage.json"
            out.write_text("previous\n", encoding="utf-8")
            closed = []
            launched = type("L", (), {"hwnd": 5, "close": lambda self: closed.append(1)})()

            def failing(args, launched, uia, win):
                raise cu.Refused("the Backstage page 'Print' did not load within 15 s")
            real = cu.capture
            cu.capture = failing
            try:
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code = cu.main(["--app", "word", "--backstage", "--merge", "--out", str(out)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real
            self.assertEqual(code, 1)
            self.assertIn("'Print' did not load", err.getvalue())
            self.assertEqual(closed, [1])
            self.assertEqual(out.read_text(encoding="utf-8"), "previous\n")

    def test_a_merge_keeps_only_behaviours_and_never_an_old_record(self):
        committed = json.loads((cu.INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))
        fresh = [{k: v for k, v in r.items() if k != "behaviour"} for r in committed]
        save = next(r for r in fresh if r["id"] == "word.backstage.save")
        save.update(kind="backstagePage", target="word.backstage.save-as")  # what the fresh capture now says
        save.pop("controlType", None)
        old = [dict(r, kind="control", controlType="button") if r["id"] == "word.backstage.save" else r
               for r in committed] + [dict(committed[1], id="word.backstage.home.gone-since")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage.json"
            out.write_text(cu.render(old), encoding="utf-8")
            launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
            real, cu.capture = cu.capture, lambda *a: (copy.deepcopy(fresh), [], cu.Context("word", BUILD, set()))
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    code = cu.main(["--app", "word", "--backstage", "--merge", "--out", str(out)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
        self.assertNotIn("word.backstage.home.gone-since", written)  # the old record did not survive
        self.assertEqual(written["word.backstage.save"]["kind"], "backstagePage")  # the fresh capture's own field
        self.assertEqual(len(written), len(fresh))
        self.assertTrue(all(r.get("behaviour") == written[r["id"]].get("behaviour") for r in committed
                            if r["id"] in written and r.get("behaviour")))  # every written sentence carried

    def test_the_mode_is_word_only_and_refuses_before_touching_the_app(self):
        args = type("A", (), {"app": "excel", "backstage": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)  # nothing launched, read or pressed
        self.assertIn("Word's Backstage view only", str(ctx.exception))


class FakeWordOptions(FakeWordBackstage):
    """A Word window whose Backstage entry Options opens the Options dialog as a window of its own (D02 T01 §31).
    `categories` maps a category's label to the children its pane shows; `scrolled` maps one to the further
    children it shows only when scrolled to its end. Records every category selected and every press of Cancel."""
    DIALOG = 77

    def __init__(self, categories, opens=True, closes=True, scrolled=None):
        self.categories, self.opens, self.closes, self.scrolled = categories, opens, closes, scrolled
        self.dialog, self.cancelled, self.selected, self.scrolls = None, 0, [], []
        super().__init__({})

    def entry(self, name):
        el = super().entry(name)
        if name == "Options":
            press = el.activate

            def options():
                press()
                if self.opens:
                    self.show()
            el.activate = options
        return el

    def show(self):
        self.pane = E("Pane", "", kids=[])
        if self.scrolled is not None:
            self.pane.scroll_to = self.scroll
        items = []
        for name in self.categories:
            item = E("ListItem", name)
            item.activate = lambda name=name: self.select(name)
            items.append(item)
        ok, cancel = E("Button", "OK"), E("Button", "Cancel")
        ok.invoke = self.pressed_ok
        cancel.invoke = self.cancel
        frame = E("Group", "Word Options", rect=(100, 100, 900, 700),
                  kids=[E("List", "Categories", kids=items), self.pane, ok, cancel])
        self.dialog = E("Window", "Word Options", kids=[E("Pane", "", kids=[frame]), E("TitleBar", "")])

    def pressed_ok(self):
        raise AssertionError("the capture pressed OK")

    def select(self, name):
        self.selected.append(name)
        self.pane.name = name
        self.pane.kids = list(self.categories[name])

    def scroll(self, percent):
        self.scrolls.append(percent)
        more = self.scrolled.get(self.pane.name, []) if percent == 100 else []
        self.pane.kids = list(self.categories[self.pane.name]) + list(more)
        return True

    def cancel(self):
        self.cancelled += 1
        if self.closes:
            self.dialog = None

    def windows(self):
        return [5] + ([self.DIALOG] if self.dialog is not None else [])


def control(ctype, name, enabled=True, **more):
    el = E(ctype, name, **more)
    el.is_enabled = enabled
    return el


def heading(name, *kids):
    """A heading as Word Options shows one: its text, then the group of its controls under the same name."""
    return [E("Text", name), E("Group", name, kids=kids)]


def combo(name, *items, enabled=True, opens=True):
    """A list of fixed choices: closed it holds its button; opened, a menu of items. Logs each open and close."""
    el = control("ComboBox", name, enabled, kids=[E("Button", "Open")])
    el.log = []

    def expand():
        el.log.append("expand")
        if not opens:
            raise RuntimeError("it stayed shut")
        chosen = [E("ListItem", item) for item in items]
        el.kids = [E("Button", "Close"),
                   E("Menu", name, kids=[E("Menu", "", kids=[E("Group", " ", kids=chosen)])])]

    def collapse():
        el.log.append("collapse")
        el.kids = [E("Button", "Open")]
    el.expand, el.collapse = expand, collapse
    return el


class Flicker(E):
    """A group whose content is never the same twice."""

    def children(self):
        Flicker.reads = getattr(Flicker, "reads", 0) + 1
        return iter([E("CheckBox", f"Option {Flicker.reads}")])


class Unread(E):
    """An element that counts how often its name is read: this PC's data, which a capture must not read."""

    @property
    def name(self):
        self.__dict__["seen"] = self.__dict__.get("seen", 0) + 1
        return self.__dict__["text"]

    @name.setter
    def name(self, value):
        self.__dict__["text"] = value

    def read(self):
        return self.__dict__.get("seen", 0)


class WordOptions(unittest.TestCase):
    """The --options capture against a fake Word (D02 T01 §31)."""

    def run_capture(self, word, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.root if h == 5 else word.dialog})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def dismiss_surface(self, hwnd, element):
                word.close()
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.capture_word_options(launched, uia, W(), ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def refused(self, word, *said):
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        for text in said:
            self.assertIn(text, str(ctx.exception))

    def two_categories(self):
        self.style = combo("ScreenTip style", "Show feature descriptions", "Hide them")
        general = [
            E("Text", "General options for working with Word."),
            *heading("User Interface options",
                     control("CheckBox", "Show Mini Toolbar on selection", rect=(150, 200, 350, 220)),
                     control("CheckBox", "Enable Live Preview", enabled=False),
                     E("Text", "ScreenTip style"), self.style),
            *heading("Personalize", E("Text", "User name"), E("Edit", "User name", kids=[E("Text", "SECRET NAME")]),
                     E("Button", "Browse..."), E("Button", "Browse...")),
            E("ScrollBar", "", kids=[E("Button", "Line up")])]
        display = [*heading("Page display options", control("CheckBox", "Show white space"))]
        return FakeWordOptions({"General": general, "Display": display})

    def test_two_categories_are_recorded_in_order_and_the_dialog_is_cancelled(self):
        word = self.two_categories()
        records, ctx = self.run_capture(word)
        ui, me = "word.options.general.user-interface-options", "word.options.general.personalize"
        self.assertEqual([(r["id"], r["kind"], r.get("controlType"), r["order"]) for r in records], [
            ("word.options", "dialog", None, 0),
            ("word.options.general", "dialogTab", None, 0),
            (ui, "group", None, 0),
            (ui + ".show-mini-toolbar-on-selection", "setting", "checkBox", 0),
            (ui + ".enable-live-preview", "setting", "checkBox", 1),
            (ui + ".screentip-style", "setting", "dropdown", 2),
            (ui + ".screentip-style.show-feature-descriptions", "menuItem", None, 0),
            (ui + ".screentip-style.hide-them", "menuItem", None, 1),
            (me, "group", None, 1),
            (me + ".user-name", "setting", "editBox", 0),
            (me + ".browse", "setting", "button", 1),
            (me + ".browse-2", "setting", "button", 2),  # a repeated label is numbered
            ("word.options.display", "dialogTab", None, 1),
            ("word.options.display.page-display-options", "group", None, 0),
            ("word.options.display.page-display-options.show-white-space", "setting", "checkBox", 0),
            ("word.options.ok", "control", "button", 2),
            ("word.options.cancel", "control", "button", 3)])
        by_id = {r["id"]: r for r in records}
        self.assertEqual(by_id["word.options"]["itemCount"], 2)  # the categories the dialog lists
        self.assertEqual(by_id["word.options.general"]["itemCount"], 8)  # two headings and six controls
        self.assertEqual(by_id["word.options.display"]["itemCount"], 2)
        self.assertEqual(by_id[ui + ".screentip-style"]["itemCount"], 2)
        self.assertIs(by_id[ui + ".enable-live-preview"]["enabled"], False)  # disabled when it was captured
        self.assertEqual([r["id"] for r in records if "enabled" in r], [ui + ".enable-live-preview"])
        self.assertEqual(by_id[ui]["parent"], "word.options.general")
        self.assertEqual(by_id[ui + ".screentip-style"]["parent"], ui)
        # A position is measured from the dialog's own corner; a choice of a list that is closed again has none.
        self.assertEqual(by_id["word.options"]["bounds"], {"x": 0, "y": 0, "width": 800, "height": 600})
        self.assertEqual(by_id[ui + ".show-mini-toolbar-on-selection"]["bounds"],
                         {"x": 50, "y": 100, "width": 200, "height": 20})
        self.assertNotIn("bounds", by_id[ui + ".screentip-style.hide-them"])
        self.assertNotIn("size", by_id["word.options.ok"])
        # Nothing was read from inside a control, the list was closed again and nothing in it was chosen.
        self.assertNotIn("SECRET", json.dumps(records))
        self.assertEqual(self.style.log, ["expand", "collapse"])
        self.assertEqual(self.style.kids[0].name, "Open")
        self.assertEqual(word.selected, ["General", "Display"])
        self.assertEqual((word.cancelled, word.dialog, word.view), (1, None, None))  # Cancel once; Backstage left
        self.assertEqual(word.pressed, ["Options"])
        self.assertIn("Options category general: 1 sentence(s) of explanation not recorded", ctx.notes)
        self.assertEqual(ctx.origin, (0, 0))  # the window's own origin is put back
        cu.word_options_check(records)
        schema = json.loads((ci.INVENTORY / "schema.json").read_text(encoding="utf-8"))
        self.assertEqual(ci.validate(records, schema, schema), [])

    def test_lists_of_this_pcs_data_are_recorded_closed_and_counted(self):
        tray, sound = combo("Default tray", "Rear Tray"), combo("Pen pressure", "Heavy", enabled=False)
        theirs, ours = combo("Choose commands from", "Popular Commands", "Acme Tab"), \
            combo("Choose commands from", "Popular Commands", "All Commands")
        shading = combo("Field shading", "Never", "\u2014\u2014\u2014", "Always")
        word = FakeWordOptions({
            "Advanced": [*heading("Print", E("Text", "Default tray"), tray, sound, E("Text", "Field shading:"),
                                  shading),
                         E("Text", "When using multiple displays"),
                         E("Group", "When using multiple displays", cls="NetUIRadioGroup",
                           kids=[E("RadioButton", "Best appearance"), E("RadioButton", "Compatibility")])],
            "Language": [E("Text", "Set the Office Language Preferences"),
                         E("DataGrid", "Display Language", kids=[E("ListItem", "Zulu of this PC")])],
            "Customize Ribbon": [E("Text", "Choose commands from"), ours,
                                 E("Tree", "Available commands list", kids=[E("TreeItem", "Accept Revision")])],
            "Quick Access Toolbar": [E("Text", "Choose commands from"), theirs, E("List", "")],
            "Add-ins": [E("Text", "Publisher"), E("Text", "Contoso Ltd"), E("Text", "Location"),
                        E("Text", "C:\\Somewhere\\addin.dll"), E("Text", "Manage"), combo("Manage", "COM Add-ins"),
                        E("Hyperlink", "Learn more")]})
        records, ctx = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        adv = "word.options.advanced"
        self.assertEqual((tray.log, sound.log, theirs.log), ([], [], []))  # never opened
        for rid in (adv + ".print.default-tray", adv + ".print.pen-pressure",
                    "word.options.quick-access-toolbar.choose-commands-from"):
            self.assertEqual((by_id[rid]["controlType"], "itemCount" in by_id[rid]), ("dropdown", False))
            self.assertFalse([r for r in records if r.get("parent") == rid])
        self.assertIs(by_id[adv + ".print.pen-pressure"]["enabled"], False)
        self.assertEqual(by_id["word.options.customize-ribbon.choose-commands-from"]["itemCount"], 2)
        self.assertEqual(by_id[adv + ".print.field-shading"]["itemCount"], 2)  # the separating line is no choice
        self.assertEqual(by_id[adv + ".print.field-shading"]["label"], "Field shading")
        radio = by_id[adv + ".when-using-multiple-displays"]
        self.assertEqual((radio["kind"], radio["controlType"], radio["itemCount"]), ("setting", "radioButton", 2))
        self.assertEqual(by_id[adv + ".when-using-multiple-displays.compatibility"]["kind"], "menuItem")
        # A list box, tree or grid is one control, and the nameless one takes the text before it.
        for rid in ("word.options.language.display-language", "word.options.customize-ribbon.available-commands-list",
                    "word.options.quick-access-toolbar.choose-commands-from-2"):
            self.assertEqual(by_id[rid]["controlType"], "listBox")
            self.assertFalse([r for r in records if r.get("parent") == rid])
        # A caption is recorded; what it names is this PC's data and is not.
        addins = [r["label"] for r in records if r.get("parent") == "word.options.add-ins"]
        self.assertEqual(addins, ["Publisher", "Location", "Manage", "Learn more"])
        text = json.dumps(records)
        for data in ("Acme", "Zulu", "Contoso", "Somewhere", "Rear Tray", "Heavy", "Accept Revision"):
            self.assertNotIn(data, text)
        self.assertEqual(by_id["word.options.language.set-the-office-language-preferences"]["controlType"], "label")
        for note in ("Options category advanced: 1 list(s) of this PC's or the open documents' data recorded "
                     "without choices",
                     "Options category advanced: 1 disabled list(s) recorded without choices",
                     "Options category language: 1 list box(es) recorded without entries",
                     "Options category add-ins: 2 text(s) after a caption not recorded (what the caption names is "
                     "this PC's data)"):
            self.assertIn(note, ctx.notes)
        cu.word_options_check(records)

    def test_this_pcs_data_is_never_read_and_not_only_left_out(self):
        # The Add-ins category shows the chosen add-in's publisher and folder as texts after their captions, and
        # its add-ins as the entries of a grid. Leaving them out of the file is not enough: they are not read.
        publisher, folder, about = Unread("Text", "Contoso Ltd"), Unread("Text", "C:\\Somewhere\\addin.dll"), \
            Unread("Text", "A helper of this PC")
        entry, language = Unread("ListItem", "Contoso Addin"), Unread("ListItem", "Zulu of this PC")
        last = Unread("Text", "The last value")
        word = FakeWordOptions({
            "Language": [E("DataGrid", "Display Language", kids=[language])],
            "Add-ins": [E("DataGrid", "Add-ins", kids=[entry]), E("Text", "Publisher"), publisher,
                        E("Text", "Location"), folder, E("Text", "Description"), about, E("Text", "Manage"),
                        combo("Manage", "COM Add-ins"), E("Button", "Go..."), E("Text", "Compatibility"), last],
            "Trust Center": [control("CheckBox", "Fine")]})
        records, ctx = self.run_capture(word)
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.options.add-ins"],
                         ["Add-ins", "Publisher", "Location", "Description", "Manage", "Go...", "Compatibility"])
        for data in (publisher, folder, about, last, entry, language):
            self.assertEqual(data.read(), 0, data.__dict__["text"])  # through every category, and the close
        self.assertIn("Options category add-ins: 4 text(s) after a caption not recorded (what the caption names is "
                      "this PC's data)", ctx.notes)
        self.assertEqual((word.cancelled, word.dialog), (1, None))
        # A text after a caption with a control after it may be that control's label, so it is read to tell, and
        # recorded only when it is not what the caption names.
        value = Unread("Text", "D:\\Elsewhere")
        word = FakeWordOptions({"Add-ins": [E("Text", "Location"), value, E("Button", "Go...")]})
        records, ctx = self.run_capture(word)
        self.assertNotIn("Elsewhere", json.dumps(records))
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.options.add-ins"],
                         ["Location", "Go..."])
        # A dialog that is not laid out as the capture knows it is refused, not searched.
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")]})
        show = word.show

        def other_layout():
            show()
            word.dialog.kids = [E("Custom", "", kids=word.dialog.kids)]
        word.show = other_layout
        self.refused(word, "Word Options is not laid out as the capture knows it")
        self.assertEqual((word.cancelled, word.dialog, word.view), (1, None, None))  # and is still cancelled

    def test_what_a_merge_publishes_is_checked_as_merged(self):
        # The fields a merge carries over were written by hand. A behaviour the schema refuses (over 1,000
        # characters) in the committed file must not ride into the published one behind a fresh capture that passes.
        fresh, ctx = self.run_capture(self.two_categories())
        live = "word.options.general.user-interface-options.enable-live-preview"
        old = [dict(r, behaviour="x" * 1001) if r["id"] == live else r for r in copy.deepcopy(fresh)]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            out.write_text(cu.render(old), encoding="utf-8")
            before = out.read_bytes()
            code, _, err = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("merged with the capture breaks the inventory's schema, so nothing is published", err)
            self.assertIn("behaviour", err)
            self.assertEqual(out.read_bytes(), before)
        # The same for the Backstage file, which merges by the same rule.
        committed = json.loads((cu.INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))
        captured = [{k: v for k, v in r.items() if k != "behaviour"} for r in committed]
        written = next(r["id"] for r in committed if r.get("behaviour"))
        old = [dict(r, behaviour="x" * 1001) if r["id"] == written else r for r in committed]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage.json"
            out.write_text(cu.render(old), encoding="utf-8")
            before = out.read_bytes()
            launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
            real, cu.capture = cu.capture, lambda *a: (copy.deepcopy(captured), [], cu.Context("word", BUILD, set()))
            try:
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = cu.main(["--app", "word", "--backstage", "--merge", "--out", str(out)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real
            self.assertEqual(code, 1)
            self.assertIn("merged with the capture breaks the inventory's schema", err.getvalue())
            self.assertEqual(out.read_bytes(), before)

    def test_a_category_is_read_whole_on_screen_or_not(self):
        below = control("CheckBox", "Allow co-authoring", is_offscreen=True)
        seen = control("CheckBox", "Show the Start screen", rect=(150, 300, 350, 320))
        word = FakeWordOptions({"General": [seen, below]}, scrolled={})
        records, ctx = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        self.assertIn("bounds", by_id["word.options.general.show-the-start-screen"])
        self.assertNotIn("bounds", by_id["word.options.general.allow-co-authoring"])  # recorded, without a position
        self.assertEqual(by_id["word.options.general"]["itemCount"], 2)
        self.assertEqual(word.scrolls, [100, 0])  # scrolled to its end, read again, and put back
        # A pane that shows more only when scrolled is recorded whole, without positions.
        late = control("CheckBox", "Only when scrolled")
        word = FakeWordOptions({"General": [control("CheckBox", "Show the Start screen", rect=(150, 300, 350, 320))]},
                               scrolled={"General": [late]})
        records, ctx = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        self.assertIn("word.options.general.only-when-scrolled", by_id)
        self.assertEqual(by_id["word.options.general"]["itemCount"], 2)
        self.assertFalse([r["id"] for r in records if r.get("parent") == "word.options.general" and "bounds" in r])
        self.assertIn("Options category General: more controls showed after scrolling; recorded whole, without "
                      "positions", ctx.notes)
        self.assertEqual(word.scrolls, [100, 0])

    def test_a_category_that_cannot_be_read_whole_refuses_the_capture_and_still_cancels(self):
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")], "Display": [Flicker("Group", "Restless")]})
        self.refused(word, "the Options category 'Display' did not show and settle within")
        self.assertEqual((word.cancelled, word.dialog, word.view), (1, None, None))
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")], "Display": [E("Calendar", "When")]})
        self.refused(word, "the Options category 'Display' could not be recorded", "is a Calendar, which the Options "
                     "capture has no rule for")
        self.assertEqual((word.cancelled, word.dialog), (1, None))  # a failure on the second category still cancels
        word = FakeWordOptions({"General": [E("Text", "General options for working with Word.")]})
        self.refused(word, "the Options category 'General' shows no heading and no control")
        word = FakeWordOptions({"General": [E("List", "")]})
        self.refused(word, "has no name and no text before it")
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")], "general": [control("CheckBox", "Fine")]})
        self.refused(word, "lists the category 'general' twice")
        self.assertEqual((word.cancelled, word.dialog), (1, None))

    def test_a_list_that_will_not_open_or_shows_nothing_refuses_the_capture(self):
        stuck = combo("Office Theme", "Black", opens=False)
        word = FakeWordOptions({"General": [stuck]})
        self.refused(word, "'Office Theme' did not open and close again (RuntimeError: it stayed shut)")
        self.assertEqual(stuck.log, ["expand", "collapse"])  # closed again whatever happened
        self.assertEqual((word.cancelled, word.dialog), (1, None))
        empty = combo("Office Theme")
        word = FakeWordOptions({"General": [empty]})
        self.refused(word, "the choices of 'Office Theme' did not show and settle within")
        self.assertEqual(empty.log, ["expand", "collapse"])
        self.assertEqual((word.cancelled, word.dialog), (1, None))

    def test_a_dialog_that_will_not_open_or_close_refuses_the_capture(self):
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")]}, opens=False)
        self.refused(word, "Word Options did not open within")
        self.assertEqual((word.cancelled, word.view), (0, None))  # nothing to cancel; Backstage was left
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")]}, closes=False)
        self.refused(word, "Word Options could not be closed with Cancel; Word is left as it is and nothing is "
                     "published")
        self.assertEqual(word.cancelled, 3)
        self.assertIsNotNone(word.dialog)
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")]})
        word.nav.kids = [k for k in word.nav.kids if k.name != "Options"]
        self.refused(word, "Backstage lists no Options entry")
        self.assertIsNone(word.view)

    def run_main(self, out, capture, launched=None, merge=True):
        closed = []
        launched = launched or type("L", (), {"hwnd": 5})()
        type(launched).close = lambda self: closed.append(1)
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--options", "--out", str(out)] + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        self.assertEqual(closed, [1])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_a_capture_that_cannot_close_the_dialog_publishes_nothing(self):
        word = FakeWordOptions({"General": [control("CheckBox", "Fine")]}, closes=False)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            out.write_text("previous\n", encoding="utf-8")
            code, _, err = self.run_main(out, lambda *a: (self.run_capture(word)[0], [], None))
            self.assertEqual(code, 1)
            self.assertIn("could not be closed with Cancel", err)
            self.assertEqual(out.read_text(encoding="utf-8"), "previous\n")
            fresh = Path(tmp) / "fresh.json"
            code, _, _ = self.run_main(fresh, lambda *a: (self.run_capture(word)[0], [], None), merge=False)
            self.assertEqual((code, fresh.exists()), (1, False))

    def test_a_merge_carries_the_sentences_written_by_hand_and_no_old_record(self):
        fresh, ctx = self.run_capture(self.two_categories())
        live = "word.options.general.user-interface-options.enable-live-preview"
        old = [dict(r, behaviour="Shows a change before it is made. Always available.") if r["id"] == live else r
               for r in copy.deepcopy(fresh)]
        old.append(dict(old[3], id="word.options.general.gone-since"))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            out.write_text(cu.render(old), encoding="utf-8")
            code, said, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertIn(f"{out}: {len(fresh)} records", said)
        self.assertEqual(written[live]["behaviour"], "Shows a change before it is made. Always available.")
        self.assertNotIn("word.options.general.gone-since", written)
        self.assertEqual(len(written), len(fresh))
        # A capture that is not whole is refused before anything is written.
        broken = [r for r in copy.deepcopy(fresh) if not r["id"].startswith("word.options.display")]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx), merge=False)
            self.assertEqual((code, out.exists()), (1, False))
            self.assertIn("the Options capture is not whole: word.options: holds 1 of the 2 categories", err)
        # Nor is one the checker's schema would refuse: a label that reads as an address.
        named = copy.deepcopy(fresh)
        next(r for r in named if r["id"] == live)["label"] = "See contoso.md"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            code, _, err = self.run_main(out, lambda *a: (named, [], ctx), merge=False)
            self.assertEqual((code, out.exists()), (1, False))
            self.assertIn("the Options capture breaks the inventory's schema, so nothing is published", err)
            self.assertIn("label: host name or address", err)

    def sampled(self, *answers):
        """A launched Word whose options_sample answers in turn: a sample, or the refusal reading it raised."""
        answers, asked = list(answers), []

        class L:
            hwnd = 5

            def word_action(self, action, **kwargs):
                asked.append(action)
                answer = answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return {"hwnd": 5, "sample": answer}
        return L(), asked

    def test_the_options_must_be_as_they_were_or_nothing_is_published(self):
        fresh, ctx = self.run_capture(self.two_categories())
        sample = dict({name: 1 for name in cu.word_options.SAMPLE}, SaveInterval=10)
        unreadable = cu.Refused("Word's option SaveInterval could not be read; nothing is published")

        def run(launched, out, ran=None):
            def capture(args, launched, uia, win):
                def walk():
                    if ran is not None:
                        ran.append(1)
                    return copy.deepcopy(fresh)
                return cu.options_unchanged(launched, walk), [], ctx
            return self.run_main(out, capture, launched=launched)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "options.json"
            launched, asked = self.sampled(dict(sample), dict(sample))
            code, _, err = run(launched, out)
            self.assertEqual((code, err, asked), (0, "", ["options_sample", "options_sample"]))
            self.assertEqual(len(json.loads(out.read_text(encoding="utf-8"))), len(fresh))
            published = out.read_bytes()
            # A changed option: refused, named, neither value printed, the file as it was.
            launched, _ = self.sampled(dict(sample), dict(sample, SaveInterval=7, Overtype=0))
            code, said, err = run(launched, out)
            self.assertEqual(code, 1)
            self.assertIn("Word's options are not as they were before the capture (Overtype, SaveInterval); nothing "
                          "is published", err)
            for value in ("10", "7"):
                self.assertNotIn(value, err + said)
            self.assertEqual(out.read_bytes(), published)
            # An option that cannot be read, before or after: the same, and before means the dialog never opens.
            for answers, walked in (((unreadable,), []), ((dict(sample), unreadable), [1])):
                ran = []
                launched, _ = self.sampled(*answers)
                code, said, err = run(launched, out, ran)
                self.assertEqual((code, ran), (1, walked))
                self.assertIn("Word's option SaveInterval could not be read; nothing is published", err)
                self.assertEqual(out.read_bytes(), published)
            # A sample that is not the one asked for is not a sample.
            short = {name: 1 for name in cu.word_options.SAMPLE[:-1]}
            launched, _ = self.sampled(short)
            code, _, err = run(launched, out)
            self.assertEqual(code, 1)
            self.assertIn("Word did not report the options the capture samples", err)
            self.assertEqual(out.read_bytes(), published)

    def test_the_sample_is_read_from_words_own_options_and_a_failed_read_names_the_option(self):
        class Options:
            def __getattr__(self, name):
                if name == "SaveInterval" and self.broken:
                    raise RuntimeError("secret value 42 could not be marshalled")
                return True if name != "SaveInterval" else 10
        options = Options()
        options.__dict__["broken"] = False
        launched = object.__new__(cu.Launched)
        launched.key, launched.hwnd = "word", 5
        launched.app = type("App", (), {"Options": options})()
        launched._check_alone_impl = lambda: None
        answer = launched._word_action_impl("options_sample")
        self.assertEqual(sorted(answer["sample"]), sorted(cu.word_options.SAMPLE))
        self.assertEqual((answer["sample"]["SaveInterval"], answer["sample"]["Overtype"]), (10, 1))
        options.__dict__["broken"] = True
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("options_sample")
        self.assertEqual(str(ctx.exception), "Word's option SaveInterval could not be read; nothing is published")

    def test_the_mode_is_word_only_and_refuses_before_touching_the_app(self):
        args = type("A", (), {"app": "excel", "options": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)  # nothing launched, read or pressed
        self.assertIn("Word's Options dialog only", str(ctx.exception))


def pane_menu(name, *items):
    """A menu of a pane: closed it holds nothing; opened, a menu of its items under itself. Logs each open and close."""
    el = E("MenuItem", name)
    el.log = []

    def expand():
        el.log.append("expand")
        el.kids = [E("Menu", name, kids=[E("Pane", "", kids=[E("Menu", "", kids=[
            E("Group", " ", kids=[E("MenuItem", item) for item in items])])])])]

    def collapse():
        el.log.append("collapse")
        el.kids = []
    el.expand, el.collapse, el.expand_state = expand, collapse, lambda: 0
    return el


PANE_RECTS = {"left": (0, 178, 350, 1010), "right": (1570, 178, 1920, 1010), "bottom": (0, 740, 1920, 1010),
              "top": (0, 178, 1920, 400), "floating": (100, 100, 311, 328)}


class FakeWordPanes:
    """Word's window with its docks (D02 T01 §32). A pane's command shows that pane where `docks` says; its own
    Close button closes it. `bodies` maps a pane's slug to the controls its body shows (the required ones when not
    given). Logs every Word action asked of it."""

    def __init__(self, bodies=None, docks=None, showing=(), unopenable=(), stuck=()):
        self.specs = {spec["slug"]: spec for spec in cu.word_panes.PANES}
        self.bodies, self.docks = dict(bodies or {}), dict(docks or {})
        self.unopenable, self.stuck = set(unopenable), set(stuck)
        self.open, self.shape, self.log, self.bars = [], False, [], {}
        self.root = E("Window", "Document1 - Word", rect=(0, 0, 1920, 1040))
        for slug in showing:
            self.show(slug)
        self.layout()

    def dock_of(self, slug):
        return self.docks.get(slug, self.specs[slug]["docks"][0])

    def body(self, slug):
        if slug in self.bodies:
            return self.bodies[slug]
        made, unnamed = [], {role: list(labels) for role, labels in cu.word_panes.UNNAMED.get(slug, {}).items()}
        roles = {"button": "Button", "editBox": "Edit", "splitButton": "SplitButton", "tab": "TabItem",
                 "checkBox": "CheckBox", "menu": "MenuItem"}
        for label, ctype in self.specs[slug]["required"]:
            role = next((r for r, labels in unnamed.items() if label in labels), None)
            if role:
                made.append(E(role, "", kids=[Unread("ListItem", "an entry of this PC")] if role != "Button" else []))
            elif ctype == "listBox":
                made.append(E("Document", label))
            elif ctype == "menu":
                made.append(pane_menu(label, "First choice", "Second choice"))
            else:
                made.append(E(roles[ctype], label))
        return made

    def bar(self, slug):
        title, close = self.specs[slug]["title"], E("Button", "Close pane")

        def press():
            if slug not in self.stuck:
                self.open.remove(slug)
                self.layout()
        close.invoke = press
        host = E("Pane", title, cls="NetUINativeHWNDHost", kids=[E("Pane", "", kids=[E("TitleBar", "", kids=[
            E("MenuItem", "Task Pane Options"), close])])])
        work = E("Window", title, cls="MsoWorkPane", kids=[E("Pane", "", kids=[E("Pane", "", kids=[
            E("Custom", title, kids=self.body(slug))])])])
        return E("ToolBar", "", cls="MsoCommandBar", rect=PANE_RECTS[self.dock_of(slug)], kids=[host, work])

    def show(self, slug):
        twin = {"reviewing-vertical": "reviewing-horizontal", "reviewing-horizontal": "reviewing-vertical"}.get(slug)
        if twin in self.open:  # one Reviewing pane, in one form at a time
            self.open.remove(twin)
        if slug not in self.open:
            self.open.append(slug)
            self.bars[slug] = self.bar(slug)

    def layout(self):
        status = E("ToolBar", "", cls="MsoCommandBar", kids=[E("Pane", "", cls="NUIPane", kids=[E("Button", "Zoom")])])
        kids = [E("Pane", "MsoDockTop", cls="MsoCommandBarDock", kids=[E("ToolBar", "", cls="MsoCommandBar")])]
        for side in ("left", "right", "top", "bottom"):
            bars = [self.bars[s] for s in self.open if self.dock_of(s) == side]
            if side == "bottom":
                bars.append(status)
            if bars:
                kids.append(E("Pane", "MsoDock" + side.title(), cls="MsoCommandBarDock", kids=bars))
        kids += [self.bars[s] for s in self.open if self.dock_of(s) == "floating"]
        self.root.kids = kids + [E("Pane", "", cls="_WwF")]

    def word_action(self, action, **kwargs):
        self.log.append((action, kwargs.get("command")) if kwargs else (action,))
        if action == "pane_shape":
            self.shape = True
        elif action == "drop_pane_shape":
            self.shape = False
        elif action == "run_mso":
            slug = next(s for s, spec in self.specs.items() if spec["command"] == kwargs["command"])
            if self.specs[slug].get("shape") and not self.shape:
                raise cu.Refused(f"Word's command {kwargs['command']} is not available now")
            if slug not in self.unopenable:
                self.show(slug)
                self.layout()
        return {"hwnd": 5}

    def showing(self):
        return sorted((self.specs[s]["title"], self.dock_of(s)) for s in self.open)


class WordPanes(unittest.TestCase):
    """The --panes capture against a fake Word (D02 T01 §32)."""

    def run_capture(self, word, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.root})()
        launched = type("L", (), {"hwnd": 5, "check_alone": lambda self: None,
                                  "word_action": lambda self, action, **kw: word.word_action(action, **kw)})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.capture_word_panes(launched, uia, None, ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def refused(self, word, *said):
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        for text in said:
            self.assertIn(text, str(ctx.exception))

    def test_each_pane_is_opened_alone_by_its_command_recorded_and_closed(self):
        status, entry = Unread("Text", "3 of 24 items of this PC"), Unread("ListItem", "Copied text of the owner")
        options = pane_menu("Options", "Show Office Clipboard Automatically", "Collect Without Showing")
        word = FakeWordPanes(bodies={"clipboard": [
            E("Button", "Paste All"), E("Button", "Clear All"), status, E("List", "", kids=[entry]), options,
            E("ScrollBar", "")]})
        records, ctx = self.run_capture(word)
        panes = [r for r in records if r["kind"] == "pane"]
        self.assertEqual([(r["id"], r["label"], r["dock"], r["order"]) for r in panes], [
            ("word.panes.navigation", "Navigation", "left", 0), ("word.panes.styles", "Styles", "floating", 1),
            ("word.panes.clipboard", "Clipboard", "left", 2),
            ("word.panes.reviewing-vertical", "Revisions", "left", 3),
            ("word.panes.reviewing-horizontal", "Revisions", "bottom", 4),
            ("word.panes.editor", "Editor", "left", 5), ("word.panes.selection", "Selection", "left", 6),
            ("word.panes.format-shape", "Format Shape", "left", 7)])
        by_id = {r["id"]: r for r in records}
        self.assertEqual(by_id["word.panes.navigation"]["bounds"], {"x": 0, "y": 178, "width": 350, "height": 832})
        self.assertEqual(by_id["word.panes.reviewing-horizontal"]["bounds"],
                         {"x": 0, "y": 740, "width": 1920, "height": 270})  # along the bottom, as wide as the window
        self.assertEqual(by_id["word.panes.styles"]["bounds"]["width"], 211)
        for spec in cu.word_panes.PANES:
            self.assertEqual(by_id[cu.word_panes.pane_id(spec)]["openedBy"], spec["openedBy"])
            self.assertNotIn("parent", by_id[cu.word_panes.pane_id(spec)])
        clip = [(r["id"][len("word.panes.clipboard."):], r["kind"], r.get("controlType"), r["order"])
                for r in records if r["id"].startswith("word.panes.clipboard.")]
        self.assertEqual(clip, [
            ("task-pane-options", "control", "menu", 0), ("close-pane", "control", "button", 1),
            ("paste-all", "control", "button", 2), ("clear-all", "control", "button", 3),
            ("clipboard-items", "control", "listBox", 4), ("options", "control", "menu", 5),
            ("options.show-office-clipboard-automatically", "menuItem", None, 0),
            ("options.collect-without-showing", "menuItem", None, 1)])
        self.assertEqual(by_id["word.panes.clipboard"]["itemCount"], 6)  # its controls; a choice is not one
        self.assertEqual(by_id["word.panes.clipboard.options"]["itemCount"], 2)
        self.assertNotIn("itemCount", by_id["word.panes.clipboard.task-pane-options"])  # recorded closed, by rule
        self.assertNotIn("size", by_id["word.panes.clipboard.paste-all"])
        self.assertNotIn("bounds", by_id["word.panes.clipboard.options.collect-without-showing"])
        self.assertEqual(options.log, ["expand", "collapse"])
        # The owner's data in a pane is not read: neither a text nor an entry of a list.
        self.assertEqual((status.read(), entry.read()), (0, 0))
        self.assertIn("Clipboard pane (clipboard): 1 text(s) not read (a pane's texts are its data and its state)",
                      ctx.notes)
        # Each pane by its own command, the shape only for Format Shape, and Word as it was found.
        self.assertEqual(word.log, [("pane_snapshot",)] + [
            ("run_mso", spec["command"]) for spec in cu.word_panes.PANES[:-1]] + [
            ("pane_shape",), ("run_mso", "ObjectFormatDialog"), ("drop_pane_shape",), ("pane_restored",)])
        self.assertEqual((word.showing(), word.shape), ([], False))
        cu.word_panes_check(records)  # whole by the hand-written list, each opener a record of the ribbon inventory
        schema = json.loads((ci.INVENTORY / "schema.json").read_text(encoding="utf-8"))
        self.assertEqual(ci.validate(records, schema, schema), [])

    def test_word_is_put_back_as_it_was_found(self):
        # Navigation at the side and the Reviewing pane along the bottom were showing: both show again, the
        # Reviewing pane in its own form and not in the one captured last.
        word = FakeWordPanes(showing=("navigation", "reviewing-horizontal"), docks={"editor": "right"})
        found = word.showing()
        records, _ = self.run_capture(word)
        self.assertEqual(word.showing(), found)
        self.assertEqual(found, [("Navigation", "left"), ("Revisions", "bottom")])
        self.assertEqual({r["id"]: r["dock"] for r in records if r["kind"] == "pane"}["word.panes.editor"], "right")
        self.assertEqual(word.log[-3:], [("run_mso", "NavigationPaneShowHide"),
                                         ("run_mso", "ReviewReviewingPaneHorizontal"), ("pane_restored",)])
        # A pane the capture has no command for could not be put back, so nothing is touched.
        word = FakeWordPanes()
        word.specs["stranger"] = {"slug": "stranger", "title": "Researcher", "command": "X", "docks": ("right",),
                                  "required": ()}
        word.show("stranger")
        word.layout()
        self.refused(word, "a pane the capture could not put back is showing (Researcher); close it and run again")
        self.assertEqual((word.log, word.showing()), ([], [("Researcher", "right")]))

    def test_a_pane_that_fails_refuses_the_capture_and_word_is_still_put_back(self):
        word = FakeWordPanes(showing=("navigation",), unopenable=("selection",))
        self.refused(word, "the Selection pane did not open within", "of SelectionPane")
        self.assertEqual((word.showing(), word.shape), ([("Navigation", "left")], False))
        # The horizontal form's command showed a pane at the side: that is not the horizontal form.
        word = FakeWordPanes(docks={"reviewing-horizontal": "left"})
        self.refused(word, "ReviewReviewingPaneHorizontal showed the Revisions pane docked left, and its pane docks "
                     "bottom or top")
        self.assertEqual(word.showing(), [])
        # A pane without a control the hand-written list says it must show was not captured whole.
        word = FakeWordPanes(bodies={"selection": [E("Button", "Show All"), E("Tree", "")]})
        self.refused(word, "the Selection pane does not show Hide All (button), Bring Forward (button), Send Backward "
                     "(button)", "it shows: Task Pane Options (menu), Close pane (button), Show All (button), Objects "
                     "(listBox)")
        self.assertEqual(word.showing(), [])
        # A control the capture cannot name, or has no rule for, is not dropped without a word.
        word = FakeWordPanes(bodies={"navigation": [E("Button", "")]})
        self.refused(word, "a Button in the Navigation pane has no name")
        word = FakeWordPanes(bodies={"navigation": [E("Calendar", "When")]})
        self.refused(word, "is a Calendar, which the pane capture has no rule for")
        # A pane that will not close, and one that cannot be put back.
        word = FakeWordPanes(stuck=("styles",))
        self.refused(word, "the Styles pane could not be closed; Word is left as it is and nothing is published")
        self.assertNotIn(("pane_restored",), word.log)  # the parent is never told the panes are back
        word = FakeWordPanes(showing=("clipboard",))
        word.unopenable.add("clipboard")  # it shows now and will not open again
        self.refused(word, "the Clipboard pane did not open within")
        # The shape Format Shape needed is dropped when its pane fails.
        word = FakeWordPanes(bodies={"format-shape": [E("Button", "Fill")]})
        self.refused(word, "the Format Shape pane does not show Line (button)")
        self.assertEqual((word.shape, word.showing()), (False, []))

    def test_one_cleanup_step_that_fails_does_not_stop_the_others(self):
        # Navigation was showing; the Styles pane will not close. Navigation is still put back and the shape still
        # dropped, and what failed is said with the rest.
        word = FakeWordPanes(showing=("navigation",), stuck=("styles",))
        self.refused(word, "the Styles pane could not be closed", "and Word's panes could not all be put back as "
                     "they were found (the Styles pane could not be closed")
        self.assertEqual(word.showing(), [("Navigation", "left"), ("Styles", "floating")])
        self.assertEqual(word.shape, False)
        # A later pane fails after Format Shape's shape exists: the shape is dropped although a pane is stuck.
        word = FakeWordPanes(showing=("navigation",), stuck=("format-shape",),
                             bodies={"format-shape": [E("Button", "Fill")]})
        self.refused(word, "the Format Shape pane does not show Line (button)",
                     "the Format Shape pane could not be closed")
        self.assertEqual((word.shape, ("Navigation", "left") in word.showing()), (False, True))

    def stopped_word(self, pressed, obeys=True):
        """Word as the parent process sees it by its object model: which pane toggles are pressed, a document of
        the capture's own, and a launcher object built without starting anything."""
        ran = []

        class Bars:
            def GetPressedMso(self, command):
                if command not in pressed:
                    raise RuntimeError("this control has no pressed state")
                return pressed[command]

            def ExecuteMso(self, command):
                ran.append(command)
                if not obeys:
                    return
                pressed[command] = not pressed[command]
                twin = {"ReviewReviewingPaneVertical": "ReviewReviewingPaneHorizontal",
                        "ReviewReviewingPaneHorizontal": "ReviewReviewingPaneVertical"}.get(command)
                if twin and pressed[command]:
                    pressed[twin] = False
        deleted = []

        class Shape:
            def __init__(self, name):
                self.Name = name

            def Delete(self):
                deleted.append(self.Name)

        class Shapes:
            items = [Shape("Operator's own"), Shape("PaneCaptureShape")]
            Count = 2

            def __call__(self, index):
                return self.items[index - 1]
        doc = type("Doc", (), {"Shapes": Shapes(), "Saved": False})()
        launched = object.__new__(cu.Launched)
        launched.key, launched.hwnd, launched.created = "word", 5, [doc]
        launched.app = type("App", (), {"CommandBars": Bars()})()
        launched._check_alone_impl = lambda: None
        return launched, ran, deleted, doc

    def test_a_capture_that_was_stopped_is_put_right_by_the_process_that_owns_word(self):
        # The worker that walks the panes can be stopped (Ctrl+C, a time limit) between closing a pane and putting
        # it back. The parent kept what the object model says of the panes, and puts that back before Word closes.
        found = {"NavigationPaneShowHide": True, "SelectionPane": False, "ReviewReviewingPaneVertical": False,
                 "ReviewReviewingPaneHorizontal": True}
        pressed = dict(found)
        launched, ran, deleted, doc = self.stopped_word(pressed)
        launched._word_action_impl("pane_snapshot")
        self.assertEqual(launched._pane_snapshot, dict(found, StylesPane=None, ShowClipboard=None,
                                                       WritingAssistanceCheckDocument=None, ObjectFormatDialog=None))
        # The worker closed Navigation, left Selection open and the Reviewing pane in its other form, and died.
        pressed.update(NavigationPaneShowHide=False, SelectionPane=True, ReviewReviewingPaneVertical=True,
                       ReviewReviewingPaneHorizontal=False)
        launched._restore_panes_impl()
        self.assertEqual(pressed, found)
        self.assertEqual((deleted, doc.Saved), (["PaneCaptureShape"], True))  # its own shape, and no other
        self.assertIsNone(launched._pane_snapshot)
        ran.clear()
        launched._restore_panes_impl()  # nothing is kept, so nothing is done
        self.assertEqual(ran, [])
        # Word is closed only after that: the close begins with it.
        launched._restore_panes_impl = lambda: (_ for _ in ()).throw(KeyError("restored first"))
        with self.assertRaises(KeyError):
            launched._close_impl(1.0)

    def test_a_pane_the_parent_cannot_put_back_leaves_word_running_and_says_so(self):
        pressed = {"NavigationPaneShowHide": True, "SelectionPane": False, "ReviewReviewingPaneVertical": False,
                   "ReviewReviewingPaneHorizontal": False}
        launched, ran, _deleted, _doc = self.stopped_word(pressed, obeys=False)
        launched._word_action_impl("pane_snapshot")
        pressed["NavigationPaneShowHide"] = False
        with self.assertRaises(cu.Refused) as ctx:
            launched._restore_panes_impl()
        self.assertIn("Word's panes could not be put back after the capture stopped (NavigationPaneShowHide); Word "
                      "is left running so that they can be put right", str(ctx.exception))
        self.assertIsNotNone(launched._pane_snapshot)
        self.assertEqual(ran, ["NavigationPaneShowHide"] * 2)  # it tries, and stops trying

    def test_the_parent_attempts_every_repair_and_names_only_what_it_could_not_put_back(self):
        # One command that does not obey, and a shape that cannot be deleted, do not keep the other panes from
        # being put back.
        found = {"NavigationPaneShowHide": True, "SelectionPane": False, "ReviewReviewingPaneVertical": False,
                 "ReviewReviewingPaneHorizontal": True}
        pressed = dict(found)
        launched, ran, deleted, doc = self.stopped_word(pressed)
        launched._word_action_impl("pane_snapshot")
        bars = launched.app.CommandBars
        obey = type(bars).ExecuteMso

        def stubborn(self, command):
            if command == "NavigationPaneShowHide":
                ran.append(command)
                raise RuntimeError("Word refuses this now")
            obey(self, command)
        type(bars).ExecuteMso = stubborn

        def no_delete():
            raise RuntimeError("the shape is locked")
        doc.Shapes.items[1].Delete = no_delete
        pressed.update(NavigationPaneShowHide=False, SelectionPane=True, ReviewReviewingPaneVertical=True,
                       ReviewReviewingPaneHorizontal=False)
        with self.assertRaises(cu.Refused) as ctx:
            launched._restore_panes_impl()
        # Selection and the Reviewing pane's form are back although Navigation and the shape are not.
        self.assertEqual({k: v for k, v in pressed.items() if k != "NavigationPaneShowHide"},
                         {k: v for k, v in found.items() if k != "NavigationPaneShowHide"})
        self.assertIn("could not be put back after the capture stopped (the capture's shape could not be deleted "
                      "(RuntimeError), NavigationPaneShowHide); Word is left running", str(ctx.exception))
        self.assertEqual(ran.count("NavigationPaneShowHide"), 2)
        self.assertIsNotNone(launched._pane_snapshot)
        # The worker's own word that the panes are back is checked against the object model too.
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("pane_restored")
        self.assertIn("Word's panes are not as they were found (NavigationPaneShowHide)", str(ctx.exception))
        pressed["NavigationPaneShowHide"] = True
        launched._word_action_impl("pane_restored")
        self.assertIsNone(launched._pane_snapshot)
        # A launcher that never took a snapshot (every other capture) asks Word nothing when it closes.
        bare = object.__new__(cu.Launched)
        self.assertIsNone(bare._restore_panes_impl())

    def test_an_interrupted_capture_still_closes_word_which_puts_the_panes_back(self):
        closed = []
        launched = type("L", (), {"hwnd": 5, "close": lambda self: closed.append(1)})()

        def interrupted(*args):
            raise KeyboardInterrupt
        real, cu.capture = cu.capture, interrupted
        try:
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(KeyboardInterrupt):
                cu.main(["--app", "word", "--panes", "--out", str(Path(tmp) / "panes.json")],
                        launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        self.assertEqual(closed, [1])

    def run_main(self, out, capture, merge=True):
        launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--panes", "--out", str(out)] + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        return code, stdout.getvalue(), stderr.getvalue()

    def test_a_merge_publishes_the_fresh_facts_with_the_sentences_written_by_hand(self):
        fresh, ctx = self.run_capture(FakeWordPanes(docks={"editor": "right"}))
        sentence = "Opens the Navigation pane. Always available."
        old = copy.deepcopy(fresh)
        for rec in old:
            if rec["id"] == "word.panes.editor":
                rec.update(dock="left", itemCount=9)  # where it docked, and what it held, at the last capture
            if rec["id"] == "word.panes.navigation":
                rec["behaviour"] = sentence
        gone = dict(next(r for r in old if r["id"] == "word.panes.editor.document-statistics"),
                    id="word.panes.editor.gone-since", label="Gone since")
        old = [r for r in old if r["id"] != "word.panes.navigation.results"] + [gone]  # one added since, one removed
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "panes.json"
            out.write_text(cu.render(old), encoding="utf-8")
            code, said, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
        self.assertEqual(written["word.panes.editor"]["dock"], "right")
        self.assertEqual(written["word.panes.editor"]["itemCount"],
                         next(r for r in fresh if r["id"] == "word.panes.editor")["itemCount"])
        self.assertIn("word.panes.navigation.results", written)
        self.assertNotIn("word.panes.editor.gone-since", written)
        self.assertEqual(written["word.panes.navigation"]["behaviour"], sentence)
        self.assertEqual(len(written), len(fresh))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "panes.json"
            # A capture that is not whole publishes nothing, on its own or merged.
            broken = [r for r in copy.deepcopy(fresh) if not r["id"].startswith("word.panes.selection")]
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx), merge=False)
            self.assertEqual((code, out.exists()), (1, False))
            self.assertIn("the pane capture is not whole: the Selection pane (word.panes.selection) is not recorded",
                          err)
            # Nor does a merge that carries in a hand-written field the schema refuses.
            long = [dict(r, behaviour="x" * 1001) if r["id"] == "word.panes.navigation" else r
                    for r in copy.deepcopy(fresh)]
            out.write_text(cu.render(long), encoding="utf-8")
            before = out.read_bytes()
            code, _, err = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("merged with the capture breaks the inventory's schema", err)
            self.assertEqual(out.read_bytes(), before)

    def test_a_failed_capture_publishes_nothing(self):
        word = FakeWordPanes(unopenable=("editor",))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "panes.json"
            out.write_text("previous\n", encoding="utf-8")
            code, _, err = self.run_main(out, lambda *a: (self.run_capture(word)[0], [], None))
            self.assertEqual(code, 1)
            self.assertIn("the Editor pane did not open", err)
            self.assertEqual(out.read_text(encoding="utf-8"), "previous\n")

    def test_words_own_actions_run_a_panes_command_only_and_leave_no_shape(self):
        ran, deleted = [], []

        class Shape:
            def __init__(self, name):
                self.Name = name

            def Select(self):
                ran.append(("select", self.Name))

            def Delete(self):
                deleted.append(self.Name)

        class Shapes:
            def __init__(self):
                self.items = [Shape("Operator's own")]
                self.Count = 1

            def AddShape(self, *args):
                self.items.append(Shape(""))
                self.Count = len(self.items)
                return self.items[-1]

            def __call__(self, index):
                return self.items[index - 1]
        doc = type("Doc", (), {"Shapes": Shapes(), "Saved": False})()
        bars = type("Bars", (), {"GetEnabledMso": lambda self, c: c != "SelectionPane",
                                 "ExecuteMso": lambda self, c: ran.append(("mso", c))})()
        launched = object.__new__(cu.Launched)
        launched.key, launched.hwnd, launched.created = "word", 5, [doc]
        launched.app = type("App", (), {"CommandBars": bars})()
        launched._check_alone_impl = lambda: None
        launched._word_action_impl("run_mso", command="StylesPane")
        self.assertEqual(ran, [("mso", "StylesPane")])
        for command, said in (("FileSave", "run_mso runs the command of a task pane only, not 'FileSave'"),
                              ("SelectionPane", "Word's command SelectionPane is not available now")):
            with self.assertRaises(cu.Refused) as ctx:
                launched._word_action_impl("run_mso", command=command)
            self.assertIn(said, str(ctx.exception))
        launched._word_action_impl("pane_shape")
        self.assertEqual(ran[-1], ("select", "PaneCaptureShape"))
        launched._word_action_impl("drop_pane_shape")
        self.assertEqual((deleted, doc.Saved), (["PaneCaptureShape"], True))  # its own shape, and no other
        launched.created = []
        with self.assertRaises(cu.Refused):
            launched._word_action_impl("pane_shape")

    def test_the_mode_is_word_only_and_refuses_before_touching_the_app(self):
        args = type("A", (), {"app": "excel", "panes": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)  # nothing launched, read or pressed
        self.assertIn("Word's task panes only", str(ctx.exception))


BAR_VALUES = {"Page Number": "Page 1 of 1", "Word Count": "0 words", "Language": "English (United States)",
              "Text Predictions": "Text Predictions: Off", "Macro Recording": "Not Recording",
              "Accessibility Checker": "Accessibility: Good to go", "Zoom Out": "(Ctrl -)", "Zoom In": "(Ctrl +)"}
MENU_VALUES = {"Page Number": "Page 1 of 1", "Section": "1", "Word Count": "0 words", "Zoom": "100%",
               "Language": "English (United States)", "Signatures": "Off", "Overtype": "Insert"}
TICKED = ("Page Number", "Word Count", "Coauthoring Mode", "Language", "Zoom Slider", "Zoom")


class FakeWordStatusBar:
    """Word's window with its status bar, and the Customize Status Bar menu in a window of its own (D02 T01 §33, §39).
    Items carry their values in their names, as Word's do. Logs each opening of the menu, every toggle, and where
    Escape went."""
    MENU = 88

    def __init__(self, items=None, menu=None, opens=True, closes_on="menu", drift=None, blank=True, unread=(),
                 unticked=(), dynamic_bar=False, stuck_on=(), stuck_off=(), crowded_when_all=(), on_toggle=None,
                 initial_ticked=None):
        sb = cu.word_statusbar
        self.opens, self.closes_on, self.drift, self.blank = opens, closes_on, drift or {}, blank
        self.unread, self.unticked = set(unread), set(unticked)
        self.dynamic_bar = dynamic_bar
        self.stuck_on, self.stuck_off = set(stuck_on), set(stuck_off)
        self.crowded_when_all = set(crowded_when_all)
        self.on_toggle = on_toggle
        self.ticked = (set(initial_ticked) if initial_ticked is not None else
                       (set(sb.LABELS) - self.unticked if self.unticked else set(TICKED)))
        self.menu_labels = menu if menu is not None else [list(group) for group in sb.MENU]
        self.openings, self.escapes, self.toggles, self.showing = 0, [], [], False
        self.thumb = Unread("Thumb", "Position 57 of this PC")
        self.items = items if items is not None else self.bar_items()
        for item in self.items:
            if item.control_type == "Button":
                item.show_context_menu = self.open_menu
        self.bar = bar = E("StatusBar", "Status Bar", rect=(0, 1010, 1920, 1032), kids=self.items)
        work = E("Pane", "Status Bar", cls="MsoWorkPane", kids=[E("Pane", "", kids=[E("Pane", "", kids=[bar])])])
        self.document = Unread("Pane", "The owner's document", cls="_WwF")
        self.root = E("Window", "Document1 - Word", kids=[
            self.document, E("Pane", "MsoDockTop", cls="MsoCommandBarDock"),
            E("Pane", "MsoDockBottom", cls="MsoCommandBarDock", kids=[E("ToolBar", "", cls="MsoCommandBar",
                                                                       kids=[work])])])
        if self.dynamic_bar:
            self._sync_bar()

    def bar_items(self, ticked_filter=None):
        made, x = [], 4
        for label, zone, ctype, tick in cu.word_statusbar.BAR:
            if ticked_filter is not None and tick is not None and tick not in ticked_filter:
                continue
            if (ticked_filter is not None and label in self.crowded_when_all
                    and len([t for l, z, _c, t in cu.word_statusbar.BAR if z == "left" and t in ticked_filter]) > 4):
                continue
            if zone == "right" and x < 1400:
                x = 1441
            role = {"button": "Button", "label": "Text", "slider": "Slider"}[ctype]
            value = BAR_VALUES.get(label, "") if ctype != "slider" and not (label == "Zoom" and ctype == "button") \
                else ("100%" if ctype == "button" else "")
            name = f"{label} {value}" if value or ctype == "button" and label in ("Coauthoring Mode", "Focus") \
                else label
            el = E(role, name, rect=(x, 1011, x + 40, 1032), kids=[self.thumb] if ctype == "slider" else [])
            if role == "Button":
                el.show_context_menu = self.open_menu
            made.append(el)
            x += 43
        return made

    def _sync_bar(self):
        self.bar.kids = self.bar_items(ticked_filter=self.ticked)

    def _toggle_label(self, label):
        if self.on_toggle is not None:
            self.on_toggle(label)
        self.toggles.append(label)
        if label in self.ticked:
            if label not in self.stuck_on:
                self.ticked.remove(label)
        else:
            if label not in self.stuck_off:
                self.ticked.add(label)
        if self.dynamic_bar:
            self._sync_bar()

    def open_menu(self):
        self.openings += 1
        if not self.opens:
            return
        ticked = set(self.ticked)
        ticked ^= set(self.drift.get(self.openings, ()))
        groups = []
        for labels in self.menu_labels:
            kids = []
            for label in labels:
                value = MENU_VALUES.get(label, "")
                item = E("MenuItem", f"{label} {value}" if value else label, kids=[E("Text", value)])
                item.toggle_state = lambda label=label, ticked=ticked: (
                    None if label in self.unread else int(label in (self.ticked if self.dynamic_bar else ticked))
                )
                item.toggle = lambda label=label: self._toggle_label(label)
                kids.append(item)
            groups.append(E("Group", " ", kids=kids))
        inner = E("Menu", "Context Menu", kids=[E("Pane", "", kids=[E("Menu", "", kids=groups)])])
        self.menu = E("Menu", "Context Menu", cls="Net UI Tool Window", kids=[inner])
        self.showing = True

    def dismiss(self, target):
        self.escapes.append(target)
        if (target == self.MENU and self.closes_on == "menu") or (target == 5 and self.closes_on == "window"):
            self.showing = False

    def windows(self):
        return [5] + ([self.MENU] if self.showing else [])


class WordStatusBar(unittest.TestCase):
    """The --statusbar capture against a fake Word (D02 T01 §33)."""

    def run_capture(self, word, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.root if h == 5 else word.menu})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def dismiss_surface(self, hwnd, element=None):
                word.dismiss(hwnd)
        state = {"hwnd": 5, "new": word.blank, "saved": True}
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None,
                                  "word_action": lambda self, action, **kw: dict(state)})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.capture_word_statusbar(launched, uia, W(), ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def refused(self, word, *said):
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        for text in said:
            self.assertIn(text, str(ctx.exception))
        return str(ctx.exception)

    def test_the_bar_and_its_menu_are_recorded_and_no_value_is(self):
        word = FakeWordStatusBar()
        records, ctx = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        self.assertEqual([(r["id"], r["kind"]) for r in records[:3]], [
            ("word.statusbar", "region"), ("word.statusbar.left", "region"), ("word.statusbar.right", "region")])
        bar = [(r["id"][len("word.statusbar."):], r["label"], r["controlType"], r["order"])
               for r in records if r["kind"] == "statusItem"]
        self.assertEqual(bar, [
            ("left.formatted-page-number", "Formatted Page Number", "button", 0),
            ("left.section", "Section", "button", 1),
            ("left.page-number", "Page Number", "button", 2),
            ("left.vertical-page-position", "Vertical Page Position", "button", 3),
            ("left.line-number", "Line Number", "button", 4),
            ("left.column", "Column", "button", 5),
            ("left.word-count", "Word Count", "label", 6),
            ("left.character-count-with-spaces", "Character Count (with spaces)", "button", 7),
            ("left.coauthoring-mode", "Coauthoring Mode", "button", 8),
            ("left.language", "Language", "button", 9),
            ("left.track-changes", "Track Changes", "button", 10),
            ("left.text-predictions", "Text Predictions", "button", 11),
            ("left.overtype", "Overtype", "button", 12),
            ("left.macro-recording", "Macro Recording", "button", 13),
            ("left.accessibility-checker", "Accessibility Checker", "button", 14),
            ("right.display-settings", "Display Settings", "button", 0), ("right.focus", "Focus", "button", 1),
            ("right.read-mode", "Read Mode", "button", 2), ("right.print-layout", "Print Layout", "button", 3),
            ("right.web-layout", "Web Layout", "button", 4), ("right.zoom-out", "Zoom Out", "button", 5),
            ("right.zoom", "Zoom", "slider", 6), ("right.zoom-in", "Zoom In", "button", 7),
            ("right.zoom-2", "Zoom", "button", 8)])
        self.assertEqual(by_id["word.statusbar.left.formatted-page-number"]["bounds"],
                         {"x": 4, "y": 1011, "width": 40, "height": 21})
        self.assertEqual(by_id["word.statusbar.left.page-number"]["parent"], "word.statusbar.left")
        self.assertNotIn("bounds", by_id["word.statusbar.left"])
        menu = [r for r in records if r["kind"] == "menuItem"]
        self.assertEqual([r["label"] for r in menu], list(cu.word_statusbar.LABELS))
        self.assertEqual([r["order"] for r in menu], list(range(28)))
        self.assertEqual({r["label"] for r in menu if r["checked"]}, set(TICKED))
        self.assertTrue(all(r["checked"] is False for r in menu if r["label"] not in TICKED))
        self.assertEqual(by_id["word.statusbar.customize"]["itemCount"], 28)
        self.assertEqual(by_id["word.statusbar.customize"]["kind"], "contextMenu")
        # A value never leaves the lib: not in a record, not in a note.
        text = json.dumps(records) + json.dumps(ctx.notes)
        for value in ("1 of 1", "0 words", "English", "100%", "Not Recording", "Good to go", "Ctrl", "Insert"):
            self.assertNotIn(value, text)
        # The menu was opened twice and closed with Escape each time; nothing the rules do not ask about was read.
        self.assertEqual((word.openings, word.escapes, word.showing), (2, [88, 88], False))
        self.assertEqual((word.thumb.read(), word.document.read()), (0, 0))
        self.assertIn("status bar: 24 items on the bar; 28 in its menu, 6 of them ticked on this PC", ctx.notes)
        cu.word_statusbar_check(records, require_all=True)
        schema = json.loads((ci.INVENTORY / "schema.json").read_text(encoding="utf-8"))
        self.assertEqual(ci.validate(records, schema, schema), [])

    def test_the_bar_is_read_only_over_the_captures_own_blank_document(self):
        items = [Unread("Button", "Page Number Page 7 of 212"), Unread("Text", "Word Count 81,402 words")]
        word = FakeWordStatusBar(items=items, blank=False)
        self.refused(word, "the status bar is read only over the capture's own blank document", "nothing was read")
        self.assertEqual(([i.read() for i in items], word.openings), ([0, 0], 0))

    def test_a_menu_that_fails_refuses_the_capture_and_is_closed(self):
        word = FakeWordStatusBar(opens=False)
        self.refused(word, "the Customize Status Bar menu did not open and settle within")
        word = FakeWordStatusBar(closes_on="nothing")
        self.refused(word, "the Customize Status Bar menu could not be closed with Escape; Word is left as it is and "
                     "nothing is published")
        self.assertEqual(word.escapes[:2], [88, 5])
        # The menu's own window ignores Escape and Word's window takes it: closed, and only then.
        word = FakeWordStatusBar(closes_on="window")
        records, _ = self.run_capture(word)
        self.assertEqual((word.escapes, word.showing), ([88, 5, 88, 5], False))
        self.assertEqual(len(records), 56)
        # A tick that is not the same at the second reading: something changed the owner's bar.
        word = FakeWordStatusBar(drift={2: ("Section",)})
        self.refused(word, "the Customize Status Bar menu was not the same at a second reading (Section); nothing is "
                     "published")
        self.assertFalse(word.showing)
        # A menu that is not the one the hand-written list names.
        sb = cu.word_statusbar
        word = FakeWordStatusBar(menu=[list(group) for group in sb.MENU[:-1]] + [list(sb.MENU[-1]) + ["Dictation"]])
        self.refused(word, "the Customize Status Bar menu is not the one scripts/lib/word_statusbar.py lists (it also "
                     "shows: Dictation)")
        word = FakeWordStatusBar(menu=[list(sb.LABELS)])  # every item, in one run: the dividing lines are gone
        self.refused(word, "its items, their order or their groups differ")

    def test_a_tick_that_could_not_be_read_is_never_recorded_as_off(self):
        # An item that gives no toggle state was not read. Both readings would agree on a state nobody saw.
        word = FakeWordStatusBar(unread=("Section", "Track Changes"))
        self.refused(word, "whether these items of the Customize Status Bar menu are ticked could not be read: "
                     "Section, Track Changes; nothing is published")
        self.assertFalse(word.showing)
        word = FakeWordStatusBar(unread=set(cu.word_statusbar.LABELS))  # the whole menu gave none
        self.refused(word, "could not be read: Formatted Page Number, Section, Page Number")

    def test_the_bar_is_expected_by_the_owners_own_ticks(self):
        # Every item is ticked but Language, which the owner took off the bar: the bar is whole without it, and
        # Language is recorded from the menu alone.
        word = FakeWordStatusBar(unticked=("Language",))
        word.bar.kids = [i for i in word.bar.kids if not i.name.startswith("Language")]
        records, _ = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        self.assertNotIn("word.statusbar.left.language", by_id)
        self.assertIs(by_id["word.statusbar.customize.language"]["checked"], False)
        self.assertEqual(sum(1 for r in records if r["kind"] == "statusItem"), 23)
        cu.word_statusbar_check(records, require_all=False)
        # The view buttons go with View Shortcuts, and the slider's three parts with Zoom Slider.
        word = FakeWordStatusBar(unticked=("View Shortcuts", "Zoom Slider"))
        gone = ("Read Mode", "Print Layout", "Web Layout", "Zoom Out", "Zoom In")
        word.bar.kids = [i for i in word.bar.kids if not i.name.startswith(gone) and i.control_type != "Slider"]
        records, _ = self.run_capture(word)
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.statusbar.right"],
                         ["Display Settings", "Focus", "Zoom"])
        cu.word_statusbar_check(records)
        # The owner emptied the left zone: what stands on the bar is all right-hand, and is read so.
        left = [label for label, zone, _type, tick in cu.word_statusbar.BAR if zone == "left"]
        word = FakeWordStatusBar(unticked=left)
        word.bar.kids = [i for i in word.bar.kids if not i.name.startswith(tuple(left))]
        records, _ = self.run_capture(word)
        self.assertFalse([r for r in records if r.get("parent") == "word.statusbar.left"])
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.statusbar.right"],
                         ["Display Settings", "Focus", "Read Mode", "Print Layout", "Web Layout", "Zoom Out", "Zoom",
                          "Zoom In", "Zoom"])
        menu = {r["label"]: r["checked"] for r in records if r["kind"] == "menuItem"}
        self.assertEqual((len(menu), [label for label in left if menu[label]]), (28, []))  # every tick, as it is
        self.assertEqual({r["id"] for r in records if r["kind"] == "region"},
                         {"word.statusbar", "word.statusbar.left", "word.statusbar.right"})
        cu.word_statusbar_check(records)
        # And the right zone: Display Settings, which no tick hides, is the bar's last item and still right-hand.
        right = sorted({tick for _l, zone, _t, tick in cu.word_statusbar.BAR if zone == "right" and tick})
        word = FakeWordStatusBar(unticked=right)
        word.bar.kids = [i for i in word.bar.kids if i.rect[0] < 1400 or i.name.startswith("Display Settings")]
        records, _ = self.run_capture(word)
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.statusbar.right"],
                         ["Display Settings"])
        self.assertEqual(sum(1 for r in records if r.get("parent") == "word.statusbar.left"), 15)
        cu.word_statusbar_check(records, require_all=False)
        # Ticked and not on the bar is a bar that is not whole.
        word = FakeWordStatusBar(unticked=("Section",))
        word.bar.kids = [i for i in word.bar.kids if not i.name.startswith("Language")]
        self.refused(word, "the status bar does not show Language (left, button)")

    def test_an_item_without_its_place_is_not_published(self):
        # A window that moved loses the capture profile, and with it every position: such records are refused.
        fresh, captured = self.run_capture(FakeWordStatusBar())
        stripped = [{k: v for k, v in r.items() if k not in ("bounds", "captureProfile")} for r in fresh]
        with self.assertRaises(cu.Refused) as ctx:
            cu.word_statusbar_check(stripped)
        self.assertIn("word.statusbar.left.page-number: no bounds, so where it stands on the bar is not recorded",
                      str(ctx.exception))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "statusbar.json"
            code, _, err = self.run_main(out, lambda *a: (stripped, ["the window moved"], captured), merge=False)
            self.assertEqual((code, out.exists()), (1, False))
            self.assertIn("no bounds", err)

    def test_a_bar_that_is_not_whole_refuses_the_capture(self):
        word = FakeWordStatusBar()
        word.bar.kids = [i for i in word.bar.kids if not i.name.startswith("Language")]
        said = self.refused(word, "the status bar does not show Language (left, button)",
                            "it shows: Formatted Page Number, Section, Page Number")
        self.assertNotIn("1 of 1", said)  # the refusal names labels, never a value
        self.assertEqual(word.openings, 2)  # the menu was read first: its ticks say what the bar must show
        word = FakeWordStatusBar()
        word.bar.kids.insert(2, E("Calendar", "Today", rect=(90, 1011, 100, 1032)))
        self.refused(word, "an item of the status bar is a Calendar, which the capture has no rule for")
        word = FakeWordStatusBar()
        word.root.kids = [k for k in word.root.kids if k.name != "MsoDockBottom"]
        self.refused(word, "the status bar was not found, or did not settle, within")

    def run_main(self, out, capture, merge=True):
        launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--statusbar", "--out", str(out)] + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        return code, stdout.getvalue(), stderr.getvalue()

    def test_publishing_and_merging_follow_the_rule_of_the_other_surfaces(self):
        fresh, ctx = self.run_capture(FakeWordStatusBar())
        sentence = "Shows the page the insertion point is on. Always available."
        page = "word.statusbar.left.page-number"
        old = [dict(r, behaviour=sentence) if r["id"] == page else
               dict(r, checked=not r["checked"]) if r["id"] == "word.statusbar.customize.section" else r
               for r in copy.deepcopy(fresh)]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "statusbar.json"
            out.write_text(cu.render(old), encoding="utf-8")
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertEqual(written[page]["behaviour"], sentence)  # written by hand: carried
            self.assertIs(written["word.statusbar.customize.section"]["checked"], False)  # a fact: the fresh one
            before = out.read_bytes()
            # A capture that is not whole, a failed one, and a merge the schema refuses publish nothing.
            broken = [r for r in copy.deepcopy(fresh) if r["id"] != "word.statusbar.left.language"]
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("the status bar capture is not whole: the status bar must show Language (left, button)", err)
            word = FakeWordStatusBar(opens=False)
            code, _, err = self.run_main(out, lambda *a: (self.run_capture(word)[0], [], None))
            self.assertEqual(code, 1)
            self.assertIn("did not open and settle", err)
            self.assertEqual(out.read_bytes(), before)
            out.write_text(cu.render([dict(r, behaviour="x" * 1001) if r["id"] == page else r for r in fresh]),
                           encoding="utf-8")
            before = out.read_bytes()
            code, _, err = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("merged with the capture breaks the inventory's schema", err)
            self.assertEqual(out.read_bytes(), before)

    def test_the_real_element_wrapper_reads_a_quiet_name_only_when_it_is_asked_for(self):
        # The fakes above stand in for the wrapper; this drives the wrapper itself over raw elements whose name
        # cannot be read without the test knowing.
        touched = []

        class Raw:
            def __init__(self, role, name, cls="", kids=()):
                self.role, self._name, self.cls, self.kids = role, name, cls, list(kids)
                self.CurrentAutomationId = self.CurrentAccessKey = ""
                self.CurrentClassName, self.CurrentControlType = cls, role
                self.CurrentIsOffscreen, self.CurrentIsEnabled = False, True
                self.CurrentBoundingRectangle = type("R", (), {"left": 0, "top": 0, "right": 10, "bottom": 10})()

            @property
            def CurrentName(self):
                touched.append(self._name)
                return self._name

        class Walker:
            def GetFirstChildElement(self, raw):
                return raw.kids[0] if raw.kids else None

            def GetNextSiblingElement(self, raw):
                siblings = raw.parent.kids
                at = siblings.index(raw) + 1
                return siblings[at] if at < len(siblings) else None

        def tree(raw):
            for kid in raw.kids:
                kid.parent = raw
                tree(kid)
            return raw
        items = [Raw("Button", "Page Number Page 7 of 212", kids=[Raw("Thumb", "an inner part")]),
                 Raw("Text", "Word Count 81,402 words")]
        bar = Raw("StatusBar", "Status Bar", kids=items)
        root = tree(Raw("Window", "Document1 - Word", kids=[
            Raw("Pane", "The owner's document", "_WwF", kids=[Raw("Text", "Dear Sir, in confidence")]),
            Raw("Pane", "MsoDockBottom", "MsoCommandBarDock", kids=[Raw("ToolBar", "", "MsoCommandBar", kids=[
                Raw("Pane", "Status Bar", "MsoWorkPane", kids=[Raw("Pane", "", kids=[Raw("Pane", "", kids=[bar])])])
            ])])]))
        uia = type("Uia", (), {"walker": Walker(), "type_name": lambda self, role: role})()
        uia.element = lambda hwnd: cu.Element(uia, root)
        found = cu._status_bar(uia, 5)
        self.assertEqual(found.control_type, "StatusBar")
        # Reaching the bar read the names it steered by and nothing of the document, the items or their parts.
        self.assertNotIn("The owner's document", touched)
        self.assertNotIn("Dear Sir, in confidence", touched)
        self.assertFalse([name for name in touched if "Page Number" in name or "Word Count" in name])
        kids = cu.quiet_children(found)
        self.assertFalse([name for name in touched if "Page Number" in name or "Word Count" in name])  # still unread
        self.assertEqual(kids[1].name, "Word Count 81,402 words")  # asked for: read, once
        self.assertEqual(kids[1].name, "Word Count 81,402 words")
        self.assertEqual(touched.count("Word Count 81,402 words"), 1)
        self.assertNotIn("Page Number Page 7 of 212", touched)
        self.assertNotIn("an inner part", touched)
        loud = cu.Element(uia, items[0])  # an element that was not asked to be quiet reads its name at once
        self.assertIn("Page Number Page 7 of 212", touched)
        self.assertEqual(loud.name, "Page Number Page 7 of 212")

    def test_the_mode_is_word_only_and_refuses_before_touching_the_app(self):
        args = type("A", (), {"app": "excel", "statusbar": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)  # nothing launched, read or pressed
        self.assertIn("Word's status bar only", str(ctx.exception))


class WordStatusBarAllItemsAndRestore(unittest.TestCase):
    """D02 T01 §39: --statusbar --all-items and --restore-ticks against a fake Word."""

    def _run_capture(self, word, *, all_items=True, ticks_file=None, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.root if h == 5 else word.menu})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def dismiss_surface(self, hwnd, element=None):
                word.dismiss(hwnd)

        state = {"hwnd": 5, "new": word.blank, "saved": True}
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None,
                                  "word_action": lambda self, action, **kw: dict(state)})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                recs = cu.capture_word_statusbar(launched, uia, W(), ctx, ready=ready,
                                                 all_items=all_items, ticks_file=ticks_file)
            return recs, ctx, stderr.getvalue()
        finally:
            cu.time.sleep = real_sleep

    def _run_restore(self, word, ticks_file, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.root if h == 5 else word.menu})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def dismiss_surface(self, hwnd, element=None):
                word.dismiss(hwnd)

        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.restore_word_statusbar_ticks(launched, uia, W(), ctx, ticks_file, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def test_all_items_records_hidden_items_preserves_owner_ticks_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "word-statusbar-ticks.json"
            snapshot_seen_before_first_toggle = []

            def check_snap_exists(_label):
                if not snapshot_seen_before_first_toggle:
                    snapshot_seen_before_first_toggle.append(snap.is_file() and json.loads(snap.read_text(encoding="utf-8")))

            word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED), on_toggle=check_snap_exists)
            records, ctx, err = self._run_capture(word, all_items=True, ticks_file=snap)
            # Snapshot was written and announced BEFORE the first toggle.
            self.assertEqual(len(snapshot_seen_before_first_toggle), 1)
            expected_before = {lbl: (lbl in TICKED) for lbl in cu.word_statusbar.LABELS}
            self.assertEqual(snapshot_seen_before_first_toggle[0], expected_before)
            self.assertIn(str(snap), err)
            # All 24 blank-document items are recorded with zone, order, controlType, and bounds.
            status_items = [r for r in records if r["kind"] == "statusItem"]
            self.assertEqual(len(status_items), 24)
            self.assertIn("Formatted Page Number", {r["label"] for r in status_items})
            self.assertIn("Track Changes", {r["label"] for r in status_items})
            self.assertIn("Overtype", {r["label"] for r in status_items})
            # Published menuItem.checked matches the owner's pre-change snapshot (6 ticked), NOT all-ticked.
            menu_ticks = {r["label"]: r["checked"] for r in records if r["kind"] == "menuItem"}
            self.assertEqual(menu_ticks, expected_before)
            # Owner ticks in Word were restored and verified, and snapshot was unlinked on clean completion.
            self.assertEqual(word.ticked, set(TICKED))
            self.assertFalse(snap.exists())
            cu.word_statusbar_check(records, require_all=True)
            # Publishing an originally unticked menu item as ticked fails the pre-change snapshot comparison.
            word_bad = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            real_records = cu.word_statusbar.records

            def flipped_records(bar_node, items, menu_items, base_fn):
                built = real_records(bar_node, items, menu_items, base_fn)
                for r in built:
                    if r.get("id") == "word.statusbar.customize.formatted-page-number":
                        r["checked"] = True
                return built

            with unittest.mock.patch.object(cu.word_statusbar, "records", side_effect=flipped_records):
                with self.assertRaises(cu.Refused) as ctx_flip:
                    self._run_capture(word_bad, all_items=True, ticks_file=snap)
            self.assertIn("do not match the pre-change snapshot", str(ctx_flip.exception))
            self.assertEqual(word_bad.ticked, set(TICKED))
            self.assertFalse(snap.exists())

    def test_all_items_refuses_snapshot_write_failure_and_existing_unresolved_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Existing unresolved snapshot must refuse before touching any tick or overwriting the file.
            existing = Path(tmp) / "word-statusbar-ticks.json"
            original_payload = '{"preserved": true}\n'
            existing.write_text(original_payload, encoding="utf-8")
            word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            with self.assertRaises(cu.Refused) as ctx:
                self._run_capture(word, all_items=True, ticks_file=existing)
            self.assertIn("unresolved status bar ticks snapshot", str(ctx.exception))
            self.assertIn("--restore-ticks", str(ctx.exception))
            self.assertEqual(word.toggles, [])
            self.assertEqual(existing.read_text(encoding="utf-8"), original_payload)
            # Snapshot-write failure (target is an existing directory) refuses with zero toggles.
            bad_dir = Path(tmp) / "not-a-file"
            bad_dir.mkdir()
            word2 = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            with self.assertRaises(cu.Refused) as ctx2:
                self._run_capture(word2, all_items=True, ticks_file=bad_dir / "nested" / "x" if False else bad_dir)
            self.assertIn("unresolved status bar ticks snapshot", str(ctx2.exception))
            self.assertEqual(word2.toggles, [])
            # Unwritable snapshot via mocked os.open OSError leaves every tick untouched.
            unwritable = Path(tmp) / "cant-write.json"
            word3 = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            with unittest.mock.patch.object(cu.os, "open", side_effect=PermissionError("denied")):
                with self.assertRaises(cu.Refused) as ctx3:
                    self._run_capture(word3, all_items=True, ticks_file=unwritable)
            self.assertIn("could not write status bar ticks snapshot", str(ctx3.exception))
            self.assertEqual(word3.toggles, [])
            self.assertEqual(word3.ticked, set(TICKED))
            # TOCTOU race: snapshot created after early exists() check and before _write_ticks_snapshot is never overwritten.
            raced = Path(tmp) / "raced-ticks.json"
            raced_payload = '{"raced": true}\n'
            word4 = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            orig_open_menu = word4.open_menu

            def race_on_menu():
                if not raced.exists():
                    raced.write_text(raced_payload, encoding="utf-8")
                orig_open_menu()

            word4.open_menu = race_on_menu
            for item in word4.bar.kids:
                if item.control_type == "Button":
                    item.show_context_menu = race_on_menu
            with self.assertRaises(cu.Refused) as ctx4:
                self._run_capture(word4, all_items=True, ticks_file=raced)
            self.assertIn("unresolved status bar ticks snapshot", str(ctx4.exception))
            self.assertEqual(word4.toggles, [])
            self.assertEqual(raced.read_text(encoding="utf-8"), raced_payload)

    def test_all_items_refuses_failed_enable_and_restores_all_toggled_ticks(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "ticks.json"
            word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED), stuck_off=("Track Changes",))
            with self.assertRaises(cu.Refused) as ctx:
                self._run_capture(word, all_items=True, ticks_file=snap)
            self.assertIn("could not enable all status bar items", str(ctx.exception))
            self.assertIn("Track Changes", str(ctx.exception))
            # Every other tick that was turned on was restored in finally, and snapshot unlinked.
            self.assertEqual(word.ticked, set(TICKED))
            self.assertFalse(snap.exists())

    def test_all_items_probes_crowded_off_item_and_restores_owner_ticks(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Both an originally unticked AND an originally ticked item crowded off by competitors are probed and recorded.
            for idx, initial in enumerate((set(TICKED), set(TICKED) | {"Track Changes"})):
                snap = Path(tmp) / f"ticks-{idx}.json"
                word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=initial, crowded_when_all=("Track Changes",))
                records, _ctx, _err = self._run_capture(word, all_items=True, ticks_file=snap)
                status_labels = [r["label"] for r in records if r["kind"] == "statusItem"]
                self.assertIn("Track Changes", status_labels)
                self.assertEqual(len(status_labels), 24)
                self.assertEqual(word.ticked, initial)
                self.assertFalse(snap.exists())
                cu.word_statusbar_check(records, require_all=True)
            # Even a STATE_ONLY label (Caps Lock) that appears when competitors are hidden is probed and recorded.
            snap_caps = Path(tmp) / "ticks-caps.json"
            word_caps = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            orig_bar_items = word_caps.bar_items

            def bar_items_with_crowded_caps(ticked_filter=None):
                built = orig_bar_items(ticked_filter=ticked_filter)
                if ticked_filter is not None and "Caps Lock" in ticked_filter:
                    left_on = [t for _l, z, _c, t in cu.word_statusbar.BAR if z == "left" and t in ticked_filter]
                    if len(left_on) <= 4:
                        caps = E("Button", "Caps Lock Caps Lock", rect=(4, 1011, 64, 1032))
                        caps.show_context_menu = word_caps.open_menu
                        built.insert(0, caps)
                return built

            word_caps.bar_items = bar_items_with_crowded_caps
            word_caps._sync_bar()
            recs_caps, _ctx, _err = self._run_capture(word_caps, all_items=True, ticks_file=snap_caps)
            self.assertIn("Caps Lock", {r["label"] for r in recs_caps if r["kind"] == "statusItem"})
            self.assertEqual(word_caps.ticked, set(TICKED))
            self.assertFalse(snap_caps.exists())

    def test_all_items_restores_on_mid_capture_exception_and_reports_recovery_path_when_stuck(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Mid-capture bar-read exception after ticks changed: finally restores ticks and refuses.
            snap1 = Path(tmp) / "ticks-mid.json"
            word1 = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            real_missing = cu.word_statusbar.missing
            calls = []

            def fail_after_toggle(found_items, ticked_arg=None):
                calls.append(len(found_items))
                if len(calls) == 1:
                    raise cu.Refused("simulated bar read failure")
                return real_missing(found_items, ticked_arg)

            with unittest.mock.patch.object(cu.word_statusbar, "missing", side_effect=fail_after_toggle):
                with self.assertRaises(cu.Refused) as ctx1:
                    self._run_capture(word1, all_items=True, ticks_file=snap1)
            self.assertIn("simulated bar read failure", str(ctx1.exception))
            self.assertEqual(word1.ticked, set(TICKED))
            self.assertFalse(snap1.exists())

            # Tick that refuses to revert: all other ticks still restored, snapshot kept, recovery path reported.
            snap2 = Path(tmp) / "ticks-stuck.json"
            word2 = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED), stuck_on=("Section",))
            with self.assertRaises(cu.Refused) as ctx2:
                self._run_capture(word2, all_items=True, ticks_file=snap2)
            self.assertIn("Section", str(ctx2.exception))
            self.assertIn(str(snap2), str(ctx2.exception))
            self.assertIn("--restore-ticks", str(ctx2.exception))
            self.assertTrue(snap2.is_file())
            # Every OTHER tick except the stuck one was restored.
            self.assertEqual(word2.ticked, set(TICKED) | {"Section"})

    def test_restore_ticks_recovers_interrupted_run_retries_partial_and_replays_idempotently(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "word-statusbar-ticks.json"
            original = {lbl: (lbl in TICKED) for lbl in cu.word_statusbar.LABELS}
            snap.write_text(json.dumps(original, indent=2), encoding="utf-8")
            # Simulate interrupted run: all items left ticked, and Section is initially stuck on.
            word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(cu.word_statusbar.LABELS),
                                     stuck_on=("Section",))
            with self.assertRaises(cu.Refused) as ctx:
                self._run_restore(word, snap)
            self.assertIn("Section", str(ctx.exception))
            # All other items were restored on the partial pass.
            self.assertEqual(word.ticked, set(TICKED) | {"Section"})
            # Unstick Section and retry: succeeds and verifies full match.
            word.stuck_on.clear()
            recs, rctx = self._run_restore(word, snap)
            self.assertEqual(recs, [])
            self.assertEqual(word.ticked, set(TICKED))
            self.assertTrue(any("restored 1 status bar ticks" in n for n in rctx.notes))
            # Idempotent replay against already restored menu: zero toggles, exit cleanly.
            before_toggles = len(word.toggles)
            recs2, rctx2 = self._run_restore(word, snap)
            self.assertEqual(recs2, [])
            self.assertEqual(len(word.toggles), before_toggles)
            self.assertTrue(any("already match" in n for n in rctx2.notes))

    def test_restore_ticks_validates_entire_snapshot_with_zero_mutations_and_publishes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = {lbl: (lbl in TICKED) for lbl in cu.word_statusbar.LABELS}
            cases = [
                ("malformed", "{bad json", "valid JSON"),
                ("missing", json.dumps({k: v for k, v in good.items() if k != "Overtype"}), "missing menu items"),
                ("unknown", json.dumps({**good, "Not A Real Item": True}), "does not hold"),
                ("duplicate", '{"Page Number": true, "Page Number": false' + "".join(
                    f', {json.dumps(k)}: {json.dumps(v)}' for k, v in good.items() if k != "Page Number"
                ) + "}", "duplicate"),
                ("non-bool", json.dumps({**good, "Overtype": 1}), "booleans"),
            ]
            for name, payload, expected_err in cases:
                snap = Path(tmp) / f"{name}.json"
                snap.write_text(payload, encoding="utf-8")
                word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(cu.word_statusbar.LABELS))
                with self.assertRaises(cu.Refused) as ctx:
                    self._run_restore(word, snap)
                self.assertIn(expected_err, str(ctx.exception), name)
                self.assertEqual(word.toggles, [], name)
                self.assertEqual(word.openings, 0, name)
            # CLI main() with --restore-ticks publishes no inventory file.
            out = Path(tmp) / "should-not-exist.json"
            valid_snap = Path(tmp) / "valid.json"
            valid_snap.write_text(json.dumps(good), encoding="utf-8")
            launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
            real_capture = cu.capture
            cu.capture = lambda *a: ([], [], cu.Context("word", BUILD, set(), origin=(0, 0)))
            try:
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = cu.main(["--app", "word", "--statusbar", "--restore-ticks", str(valid_snap),
                                    "--out", str(out)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real_capture
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertFalse(out.exists())

    def test_default_snapshot_recovery_unblocks_all_items_retry_and_canonical_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            default_snap = Path(tmp) / "word-statusbar-ticks.json"
            with unittest.mock.patch.object(cu, "scratch_root", return_value=Path(tmp)):
                # 1. Interrupted --all-items leaves default snapshot on disk; retry refuses until --restore-ticks runs.
                word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED), stuck_on=("Section",))
                with self.assertRaises(cu.Refused):
                    self._run_capture(word, all_items=True)
                self.assertTrue(default_snap.is_file())
                # 2. Unstick Section, run --restore-ticks on the default snapshot: restores AND removes default snapshot.
                word.stuck_on.clear()
                self._run_restore(word, default_snap)
                self.assertEqual(word.ticked, set(TICKED))
                self.assertFalse(default_snap.exists())
                # 3. Retry --all-items now succeeds cleanly.
                recs, _ctx, _err = self._run_capture(word, all_items=True)
                self.assertEqual(sum(1 for r in recs if r["kind"] == "statusItem"), 24)
                self.assertEqual(word.ticked, set(TICKED))
                self.assertFalse(default_snap.exists())
                # 4. Replay when ticks already match also resolves the default snapshot.
                default_snap.write_text(json.dumps({lbl: (lbl in TICKED) for lbl in cu.word_statusbar.LABELS}), encoding="utf-8")
                self._run_restore(word, default_snap)
                self.assertFalse(default_snap.exists())
            # 5. Ordinary --statusbar --merge to the canonical statusbar.json destination refuses a visible-only subset.
            word_vis = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            vis_recs, vis_ctx, _ = self._run_capture(word_vis, all_items=False)
            canonical_sb = cu.INVENTORY / "word" / "statusbar.json"
            launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
            real_capture = cu.capture
            cu.capture = lambda *a: (vis_recs, [], vis_ctx)
            try:
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = cu.main(["--app", "word", "--statusbar", "--merge", "--out", str(canonical_sb)],
                                   launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
            finally:
                cu.capture = real_capture
            self.assertEqual(code, 1)
            self.assertIn("the status bar must show Track Changes", stderr.getvalue())
            # 6. validate_word_ribbon([None]) raises Refused instead of AttributeError.
            with self.assertRaises(cu.Refused):
                cu.validate_word_ribbon([None])

    def test_interruption_before_snapshot_link_leaves_no_partial_file_and_needs_no_manual_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "word-statusbar-ticks.json"
            word = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            pub_op = "rename" if os.name == "nt" else "link"
            with unittest.mock.patch.object(cu.os, pub_op, side_effect=KeyboardInterrupt("stopped before publish")):
                with self.assertRaises(KeyboardInterrupt):
                    self._run_capture(word, all_items=True, ticks_file=snap)
            # Zero toggles happened, final snapshot does NOT exist, temp file cleaned up, zero manual cleanup needed.
            self.assertEqual(word.toggles, [])
            self.assertFalse(snap.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])
            # A subsequent --all-items run immediately succeeds without manual cleanup or hard-link support on Windows.
            doc = " ".join((cu._write_ticks_snapshot.__doc__ or "").split())
            for phrase in (
                "without overwriting any existing unresolved snapshot",
                "same-directory os.rename on Windows (no hard-link requirement)",
                "os.link on POSIX",
            ):
                self.assertIn(phrase, doc)
            if os.name == "nt":
                with unittest.mock.patch.object(cu.os, "link", side_effect=OSError("hard links unsupported")):
                    recs, _ctx, _err = self._run_capture(word, all_items=True, ticks_file=snap)
            else:
                recs, _ctx, _err = self._run_capture(word, all_items=True, ticks_file=snap)
            self.assertEqual(sum(1 for r in recs if r["kind"] == "statusItem"), 24)
            self.assertEqual(word.ticked, set(TICKED))
            self.assertFalse(snap.exists())

    def test_inconclusive_crowding_probe_refuses_restores_and_publishes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Subcase A: all 24 known BAR items are visible, but the crowding probe fails to untick a competitor.
            snap_a = Path(tmp) / "ticks-probe-fail.json"
            out_a = Path(tmp) / "statusbar-a.json"
            word_a = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            real_apply = cu._apply_status_menu_ticks
            apply_calls = []

            def fail_probe_apply(uia, win, hwnd, pid, bar, desired, ready, continue_on_error=False):
                apply_calls.append(desired)
                if len(apply_calls) == 2:  # 1=enable all, 2=crowding probe, 3=finally restore
                    return [], ["Page Number"], []
                return real_apply(uia, win, hwnd, pid, bar, desired, ready, continue_on_error=continue_on_error)

            with unittest.mock.patch.object(cu, "_apply_status_menu_ticks", side_effect=fail_probe_apply):
                launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
                real_capture = cu.capture
                cu.capture = lambda *a: (self._run_capture(word_a, all_items=True, ticks_file=snap_a)[0], [], None)
                try:
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = cu.main(["--app", "word", "--statusbar", "--all-items", "--out", str(out_a)],
                                       launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
                finally:
                    cu.capture = real_capture
            self.assertEqual(code, 1)
            self.assertIn("crowding probe could not untick", stderr.getvalue())
            self.assertFalse(out_a.exists())
            self.assertEqual(word_a.ticked, set(TICKED))
            self.assertFalse(snap_a.exists())

            # Subcase B: all 24 known BAR items are visible, but the crowding probe bar read never settles.
            snap_b = Path(tmp) / "ticks-probe-unsettled.json"
            out_b = Path(tmp) / "statusbar-b.json"
            word_b = FakeWordStatusBar(dynamic_bar=True, initial_ticked=set(TICKED))
            real_settled = cu.settled
            settled_calls = []

            def unsettled_on_probe(fn, seconds):
                res = real_settled(fn, seconds)
                # settled() calls: 1=initial bar, 2=menu1, 3=menu2, 4=apply(on) menu, 5=verify(on) menu,
                # 6=post-enable bar, 7=apply(probe) menu, 8=verify(probe) menu, 9=probe bar read!
                if isinstance(res, tuple) and len(res) == 2 and getattr(res[0], "control_type", None) == "StatusBar":
                    settled_calls.append(res)
                    if len(settled_calls) == 3:
                        return None
                return res

            with unittest.mock.patch.object(cu, "settled", side_effect=unsettled_on_probe):
                launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
                real_capture = cu.capture
                cu.capture = lambda *a: (self._run_capture(word_b, all_items=True, ticks_file=snap_b)[0], [], None)
                try:
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = cu.main(["--app", "word", "--statusbar", "--all-items", "--out", str(out_b)],
                                       launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
                finally:
                    cu.capture = real_capture
            self.assertEqual(code, 1)
            self.assertIn("crowding probe status bar did not settle", stderr.getvalue())
            self.assertFalse(out_b.exists())
            self.assertEqual(word_b.ticked, set(TICKED))
            self.assertFalse(snap_b.exists())


TEST_DIALOGS = (
    {"slug": "font", "old": True, "title": "Font", "command": "FontDialog",
     "openedBy": "word.home.font.font-fontdialog", "tabs": ("Font", "Advanced"),
     "valued": {"font color": "Font Color"}},
    {"slug": "track-changes-options", "title": "Track Changes Options", "command": "ReviewChangeTrackingOptions",
     "openedBy": "word.review.markup.change-tracking-options", "tabs": ()},
    {"slug": "find-and-replace", "old": True, "title": "Find and Replace", "command": "ReplaceDialog",
     "openedBy": "word.home.editing.replace", "tabs": ("Find",), "expand": ("More >>", "<< Less")},
    {"slug": "mail-merge-recipients", "old": True, "title": "Mail Merge Recipients",
     "command": "MailMergeRecipientsEditList", "openedBy": "word.mailings.start-mail-merge.edit-recipient-list",
     "tabs": (), "unnamed": {"List": ("Recipients",)}, "recipients": True},
)
TEST_REQUIRED = {
    "font": {"Font": (("Underline style", "dropdown"), ("Hidden", "checkBox")),
             "Advanced": (("Scale", "editBox"),), "": (("OK", "button"), ("Cancel", "button"))},
    "track-changes-options": {"": (("Ink", "checkBox"), ("Reviewing Pane", "dropdown"), ("Cancel", "button"))},
    "find-and-replace": {"Find": (("Find what", "editBox"), ("More >>", "button"),
                                  ("Match case", "checkBox", "expanded"), ("Format", "menu", "expanded"))},
    "mail-merge-recipients": {"": (("Recipients", "listBox"), ("OK", "button"))},
}


def at(n):
    """A place of its own for the n-th control of a fake dialog, as a real dialog's controls have."""
    return (20, 20 + 22 * n, 220, 40 + 22 * n)


class FakeWordDialogs:
    """Word with the dialogs of TEST_DIALOGS (D02 T01 §34). A dialog's command shows it in a window of its own and
    is held until that window closes, as Word holds a modal dialog's command. Logs every Word action asked."""

    def __init__(self, opens=True, stuck=(), dirty_after=None, titles=None, tabs=None, drop=None, grow=True,
                 collapses=True):
        self.opens, self.stuck, self.dirty_after, self.collapses = opens, set(stuck), dirty_after, collapses
        self.titles, self.tabs, self.drop, self.grow = titles or {}, tabs or {}, drop or {}, grow
        self.log, self.open, self.held, self.closed_by, self.attached = [], {}, None, [], False
        self.state = {"hwnd": 5, "new": True, "saved": True, "empty": True}
        self.root = E("Window", "Document1 - Word")
        self.entry = Unread("ListItem", "A recipient of the owner")
        self.colour = Unread("Button", "Font Color (the owner's crimson)", rect=at(8))
        self.pane = combo("Reviewing Pane", "Off", "Vertical", "Horizontal")

    # ----- the dialogs
    def button(self, slug, label, n, enabled=True):
        el = control("Button", label, enabled, rect=at(n))
        if label in ("Cancel", "Close"):
            el.invoke = lambda: self.close(slug, label)
        elif label == "OK":
            el.invoke = lambda: (_ for _ in ()).throw(AssertionError("the capture pressed OK"))
        return el

    def closed_list(self, label, n):
        el = control("ComboBox", label, rect=at(n))
        el.invoke = lambda: (_ for _ in ()).throw(AssertionError(f"the capture pressed the list {label}"))
        return el

    def build(self, slug):
        title = self.titles.get(slug, cu.word_dialogs.by_slug(slug)["title"])
        if slug == "font":
            pages = {
                "Font": [E("Text", "Font:", rect=at(0)), E("Edit", "Font:", rect=at(1)),
                         E("List", "", rect=at(2), kids=[Unread("ListItem", "A font of this PC")]),
                         E("Text", "Underline style:", rect=at(3)), self.closed_list("Underline style:", 4),
                         control("CheckBox", "Hidden", rect=at(5)),
                         control("CheckBox", "Small caps", False, rect=at(6)),
                         E("Text", "Font color:", rect=at(7)), self.colour,
                         E("Edit", "RichEdit Control", cls="RichEdit20W"), E("Image", "a preview")],
                "Advanced": [E("Text", "Scale:", rect=at(0)), E("Edit", "Scale:", rect=at(1))]}
            shared = [self.button(slug, "Set As Default", 20), self.button(slug, "OK", 21),
                      self.button(slug, "Cancel", 22)]
            names = self.tabs.get(slug, ("Font", "Advanced"))
            window = E("Window", title, cls="bosa_sdm_msword")
            items = []
            for name in names:
                item = control("TabItem", name)
                item.select = lambda name=name: self.show_tab(window, strip, pages, shared, name)
                items.append(item)
            items.append(control("TabItem", "Another command's", False))
            strip = E("Tab", "", kids=items)
            self.selected = []
            self.show_tab(window, strip, pages, shared, names[0])
            return window
        if slug == "track-changes-options":
            kids = [E("Group", "Show", cls="NetUIGroupBox", kids=[
                E("Text", "Show"), control("CheckBox", "Ink"), E("Text", "Reviewing Pane"), self.pane]),
                self.button(slug, "OK", 5), self.button(slug, "Cancel", 6)]
            kids = [k for k in kids if k.name not in self.drop.get(slug, ())]
            return E("Window", title, cls="NUIDialog", kids=[E("Pane", "", kids=[E("Window", title, kids=kids)])])
        if slug == "find-and-replace":
            window = E("Window", title, cls="bosa_sdm_msword")
            item = control("TabItem", "Find")
            item.select = lambda: None
            strip = E("Tab", "", kids=[item])
            small = [E("Text", "Find what:", rect=at(0)), E("Edit", "Find what:", rect=at(1)),
                     self.button(slug, "Cancel", 4)]
            more, less = control("Button", "More >>", rect=at(3)), control("Button", "<< Less", rect=at(3))
            extra = [control("CheckBox", "Match case", rect=at(6)),
                     E("ToolBar", "MSO Generic Control Container", rect=at(7), kids=[
                         control("MenuItem", "Format", rect=at(8))])]
            more.invoke = lambda: setattr(window, "kids", [strip] + small + [less] + (extra if self.grow else []))
            less.invoke = lambda: setattr(window, "kids", [strip] + small + [more]) if self.collapses else None
            window.kids = [strip] + small + [more]
            return window
        kids = [E("List", "", rect=at(0), kids=[self.entry]), self.button(slug, "OK", 1)]
        return E("Window", title, cls="bosa_sdm_msword", kids=kids)

    def show_tab(self, window, strip, pages, shared, name):
        self.selected.append(name)
        window.kids = [strip] + list(pages[name]) + shared

    # ----- Word, as the capture asks it
    def word_action(self, action, **kwargs):
        self.log.append((action, kwargs.get("command") or kwargs.get("tab_name")) if kwargs else (action,))
        if action == "document_state":
            return dict(self.state, saved=self.state["saved"] and not self.attached)
        if action == "prepare_core_tab":
            self.attached = True
        elif action == "detach_recipients":
            self.attached = False
        elif action == "open_dialog":
            slug = next(d["slug"] for d in cu.word_dialogs.DIALOGS if d["command"] == kwargs["command"])
            self.held = slug
            if self.opens:
                self.open[slug] = self.build(slug)
        elif action == "dialog_closed":
            slug, self.held = self.held, None
            if slug in self.open:
                raise cu.Refused(f"Word's command for {slug} has not returned although its dialog is gone")
            if slug == self.dirty_after:
                self.state["saved"] = False
        return {"hwnd": 5}

    def close(self, slug, how):
        self.closed_by.append((slug, how))
        if slug not in self.stuck:
            self.open.pop(slug, None)

    def hwnd_of(self, slug):
        return 60 + [d["slug"] for d in cu.word_dialogs.DIALOGS].index(slug)

    def windows(self):
        return [5] + [self.hwnd_of(slug) for slug in self.open]

    def element(self, hwnd):
        if hwnd == 5:
            return self.root
        return next(el for slug, el in self.open.items() if self.hwnd_of(slug) == hwnd)


class WordDialogs(unittest.TestCase):
    """The --dialogs capture against a fake Word (D02 T01 §34), over a short list of dialogs of each kind."""

    def setUp(self):
        commands = frozenset(d["command"] for d in TEST_DIALOGS)
        for name, value in (("DIALOGS", TEST_DIALOGS), ("REQUIRED", TEST_REQUIRED), ("COMMANDS", commands)):
            patcher = unittest.mock.patch.object(cu.word_dialogs, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_capture(self, word, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.element(h)})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def close_window(self, hwnd, expected_pid=None, expected_class=None):
                slug = next(s for s in word.open if word.hwnd_of(s) == hwnd)
                word.close(slug, f"a close message to its window, of process {expected_pid}")
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None,
                                  "word_action": lambda self, action, **kw: word.word_action(action, **kw)})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.capture_word_dialogs(launched, uia, W(), ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def refused(self, word, *said):
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        for text in said:
            self.assertIn(text, str(ctx.exception))

    def test_dialogs_of_both_kinds_are_recorded_and_each_is_cancelled(self):
        word = FakeWordDialogs()
        records, ctx = self.run_capture(word)
        by_id = {r["id"]: r for r in records}
        font = [(r["id"][len("word.dialogs.font"):], r["kind"], r.get("controlType"), r["order"]) for r in records
                if r["id"].startswith("word.dialogs.font")]
        self.assertEqual(font, [
            ("", "dialog", None, 0),
            (".font", "dialogTab", None, 0),
            (".font.font", "setting", "editBox", 0), (".font.font-2", "setting", "listBox", 1),
            (".font.underline-style", "setting", "dropdown", 2), (".font.hidden", "setting", "checkBox", 3),
            (".font.small-caps", "setting", "checkBox", 4), (".font.font-color", "setting", "button", 5),
            (".advanced", "dialogTab", None, 1),
            (".advanced.scale", "setting", "editBox", 0),
            # What every tab shows is the dialog's own, recorded once.
            (".set-as-default", "setting", "button", 2), (".ok", "setting", "button", 3),
            (".cancel", "setting", "button", 4)])
        self.assertEqual(by_id["word.dialogs.font"]["openedBy"], "word.home.font.font-fontdialog")
        self.assertEqual(by_id["word.dialogs.font"]["itemCount"], 12)  # two tabs and ten controls
        self.assertEqual(by_id["word.dialogs.font.font"]["itemCount"], 6)
        # A colour button names the colour chosen in it: it takes its caption's label and its name is never read.
        self.assertEqual(by_id["word.dialogs.font.font.font-color"]["label"], "Font Color")
        self.assertEqual(word.colour.read(), 0)
        self.assertNotIn("crimson", json.dumps(records))
        self.assertEqual(by_id["word.dialogs.font.advanced"]["itemCount"], 1)
        self.assertIs(by_id["word.dialogs.font.font.small-caps"]["enabled"], False)
        self.assertNotIn("itemCount", by_id["word.dialogs.font.font.underline-style"])  # an old dialog's list: closed
        self.assertEqual(word.selected[-1], "Font")  # left on its first tab, as it was found
        self.assertEqual(set(word.selected), {"Font", "Advanced"})
        # The newer dialog: a heading with its controls, and a list of fixed choices read and closed again.
        track = "word.dialogs.track-changes-options"
        self.assertEqual([(r["id"][len(track):], r["kind"]) for r in records if r["id"].startswith(track)], [
            ("", "dialog"), (".show", "group"), (".show.ink", "setting"), (".show.reviewing-pane", "setting"),
            (".show.reviewing-pane.off", "menuItem"), (".show.reviewing-pane.vertical", "menuItem"),
            (".show.reviewing-pane.horizontal", "menuItem"), (".ok", "setting"), (".cancel", "setting")])
        self.assertEqual(by_id[track + ".show.reviewing-pane"]["itemCount"], 3)
        self.assertEqual(word.pane.log, ["expand", "collapse"])
        self.assertEqual(by_id[track]["itemCount"], 5)
        # A position is measured from the dialog's own corner.
        self.assertEqual(by_id["word.dialogs.font.font.hidden"]["bounds"],
                         {"x": 20, "y": 130, "width": 200, "height": 20})
        # Every dialog was cancelled, in its own way, and no entry of a list was read.
        self.assertEqual(word.closed_by, [("font", "Cancel"), ("track-changes-options", "Cancel"),
                                          ("find-and-replace", "Cancel"),
                                          ("mail-merge-recipients", "a close message to its window, of process 9")])
        self.assertEqual((word.open, word.entry.read()), ({}, 0))
        self.assertEqual(word.log[:4], [("document_state",), ("open_dialog", "FontDialog"), ("dialog_closed",),
                                        ("document_state",)])
        self.assertEqual([entry for entry in word.log if entry[0] in ("prepare_core_tab", "detach_recipients")],
                         [("prepare_core_tab", "Mailings"), ("detach_recipients",)])
        self.assertIn("dialog Font, Font: 1 list(s) recorded without choices (the lists of an old dialog are not "
                      "opened)", ctx.notes)
        cu.word_dialogs_check(records, scope="ribbon")
        schema = json.loads((ci.INVENTORY / "schema.json").read_text(encoding="utf-8"))
        self.assertEqual(ci.validate(records, schema, schema), [])

    def test_what_a_dialog_shows_only_when_expanded_is_recorded_as_such_and_the_dialog_put_back(self):
        word = FakeWordDialogs()
        records, _ = self.run_capture(word)
        find = "word.dialogs.find-and-replace.find"
        got = [(r["id"][len(find):], r.get("controlType"), r.get("condition")) for r in records
               if r["id"].startswith(find + ".")]
        self.assertEqual(got, [(".find-what", "editBox", None), (".cancel", "button", None),
                               (".more", "button", None), (".match-case", "checkBox", "expanded"),
                               (".format", "menu", "expanded")])
        by_id = {r["id"]: r for r in records}
        self.assertNotIn("itemCount", by_id[find + ".format"])  # a menu of an old dialog is never opened
        self.assertEqual(by_id[find]["itemCount"], 5)
        self.assertNotIn("word.dialogs.find-and-replace.find.less", by_id)  # the button that puts it back is no control
        # A dialog that does not expand, and one that cannot be put back, refuse the capture.
        self.refused(FakeWordDialogs(grow=False), "the Find and Replace dialog does not show Match case (checkBox, "
                     "expanded) on Find")
        word = FakeWordDialogs(collapses=False)
        self.refused(word, "the Find and Replace dialog could not be put back as it was found after More >>")
        self.assertEqual(word.closed_by[-1], ("find-and-replace", "Cancel"))  # and is cancelled all the same

    def test_a_dialog_that_fails_refuses_the_capture(self):
        word = FakeWordDialogs(opens=False)
        self.refused(word, "FontDialog opened no dialog within")
        self.assertIn(("dialog_closed",), word.log)  # the command is still seen to return
        word = FakeWordDialogs(stuck=("font",))
        self.refused(word, "the Font dialog could not be closed with its Cancel or Close button; Word is left as it "
                     "is and nothing is published")
        self.assertEqual(word.closed_by, [("font", "Cancel")] * 3)
        word = FakeWordDialogs(dirty_after="font")
        self.refused(word, "the capture's blank document is not new, empty and unchanged after the Font dialog")
        self.assertEqual(word.closed_by, [("font", "Cancel")])  # no further dialog was opened
        word = FakeWordDialogs()
        word.state["empty"] = False
        self.refused(word, "is not new, empty and unchanged before the Font dialog")
        self.assertNotIn(("open_dialog", "FontDialog"), word.log)
        self.refused(FakeWordDialogs(titles={"font": "Fonts"}), "FontDialog opened a dialog titled 'Fonts', not Font")
        self.refused(FakeWordDialogs(tabs={"font": ("Font",)}), "the Font dialog shows the tabs Font, not Font, "
                     "Advanced")
        word = FakeWordDialogs(drop={"track-changes-options": ("Cancel",)})
        self.refused(word, "the Track Changes Options dialog does not show Cancel (button) of its own")
        self.assertEqual(word.closed_by[-1][0], "track-changes-options")  # and is closed all the same
        with unittest.mock.patch.object(cu.word_dialogs, "DIALOGS", tuple(
                dict(d, old=not d.get("old")) if d["slug"] == "font" else d for d in TEST_DIALOGS)):
            self.refused(FakeWordDialogs(), "the Font dialog is not of the kind scripts/lib/word_dialogs.py says it is")

    def run_main(self, out, capture, merge=True):
        launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--dialogs", "--out", str(out)] + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        return code, stdout.getvalue(), stderr.getvalue()

    def test_publishing_and_merging_follow_the_rule_of_the_other_surfaces(self):
        fresh, ctx = self.run_capture(FakeWordDialogs())
        hidden, sentence = "word.dialogs.font.font.hidden", "Hides the text. Always available."
        old = [dict(r, behaviour=sentence) if r["id"] == hidden else r for r in copy.deepcopy(fresh)]
        old.append(dict(next(r for r in old if r["id"] == hidden), id="word.dialogs.font.font.gone-since"))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dialogs.json"
            out.write_text(cu.render(old), encoding="utf-8")
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertEqual(written[hidden]["behaviour"], sentence)
            self.assertNotIn("word.dialogs.font.font.gone-since", written)
            before = out.read_bytes()
            broken = [r for r in copy.deepcopy(fresh) if not r["id"].startswith("word.dialogs.track-changes-options")]
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("the dialog capture is not whole: the Track Changes Options dialog "
                          "(word.dialogs.track-changes-options) is not recorded", err)
            code, _, err = self.run_main(out, lambda *a: (self.run_capture(FakeWordDialogs(opens=False))[0], [], None))
            self.assertEqual(code, 1)
            self.assertIn("opened no dialog", err)
            self.assertEqual(out.read_bytes(), before)

    def held_word(self):
        """A launcher object, built without starting anything, over a Word whose dialog command is held until the
        test releases it, as Word holds the command of a modal dialog."""
        import threading
        release, ran = threading.Event(), []

        class Bars:
            def GetEnabledMso(self, command):
                return command != "TableInsertDialogWord"

            def ExecuteMso(self, command):
                ran.append(command)
                release.wait(20)
                return None
        sent = []

        class Windows:
            """Word's windows as this process sees them: its own window, and the dialog while the command is
            held. A close message to the dialog's window cancels it, when the dialog obeys."""
            obeys = True

            def windows_of(self, pid):
                return [5] + ([77] if ran and not release.is_set() else [])

            def close_window(self, hwnd, expected_pid=None, expected_class=None):
                sent.append((hwnd, expected_pid))
                if self.obeys and hwnd == 77:
                    release.set()
        launched = object.__new__(cu.Launched)
        launched.key, launched.hwnd, launched.created, launched.owned = "word", 5, [], True
        launched.proc, launched._win = type("P", (), {"pid": 9})(), Windows()
        launched.app = type("App", (), {"CommandBars": Bars()})()
        launched._check_alone_impl = lambda: None
        launched.sent = sent
        self.addCleanup(release.set)
        return launched, release, ran

    def test_a_dialogs_command_is_started_and_not_waited_for(self):
        import time as clock
        listed = frozenset({"FontDialog", "TableInsertDialogWord"})
        with unittest.mock.patch.object(cu.word_dialogs, "COMMANDS", listed):
            launched, release, ran = self.held_word()
            began = clock.monotonic()
            launched._word_action_impl("open_dialog", command="FontDialog")
            self.assertLess(clock.monotonic() - began, 2.0)  # it came back while Word still holds the command
            self.assertTrue(cu.wait_for(lambda: ran == ["FontDialog"], seconds=2.0))
            self.assertTrue(launched._dialog_held())
            for command, said in (("ParagraphDialog", "open_dialog runs the command of a listed dialog only"),
                                  ("FontDialog", "the dialog the capture opened before has not been seen closed")):
                with self.assertRaises(cu.Refused) as ctx:
                    launched._word_action_impl("open_dialog", command=command)
                self.assertIn(said, str(ctx.exception))
            release.set()  # the dialog is cancelled: Word lets the command go
            self.assertEqual(launched.word_action("dialog_closed", timeout=5.0), {"hwnd": 5})
            self.assertFalse(launched._dialog_held())
            with self.assertRaises(cu.Refused) as ctx:
                launched.word_action("dialog_closed", timeout=0.1)
            self.assertIn("no dialog was opened", str(ctx.exception))
            with self.assertRaises(cu.Refused) as ctx:
                launched._word_action_impl("open_dialog", command="TableInsertDialogWord")
            self.assertIn("Word's command TableInsertDialogWord is not available now", str(ctx.exception))

    def test_a_command_still_held_is_refused_in_time_and_word_is_not_closed_over_it(self):
        import time as clock
        with unittest.mock.patch.object(cu.word_dialogs, "COMMANDS", frozenset({"FontDialog"})):
            launched, release, ran = self.held_word()
            launched._word_action_impl("open_dialog", command="FontDialog")
            began = clock.monotonic()
            with self.assertRaises(cu.Refused) as ctx:  # its window is gone, the worker says, and Word still holds it
                launched.word_action("dialog_closed", timeout=0.3)
            self.assertLess(clock.monotonic() - began, 3.0)
            self.assertIn("Word's command FontDialog has not returned although its dialog is gone; nothing is "
                          "published, and Word is left running", str(ctx.exception))
            self.assertTrue(launched._dialog_held())
            # The capture was stopped with its dialog open. Closing Word first cancels the dialog from here, with
            # a close message to the dialog's own window and to no other, and only then closes Word.
            closed = []
            launched._call_com = lambda fn, timeout=None: closed.append("Word closed")
            launched.close()
            self.assertEqual((launched.sent, closed), ([(77, 9)], ["Word closed"]))
            self.assertFalse(launched._dialog_held())

    def test_a_dialog_that_will_not_close_keeps_word_running_and_says_so(self):
        import time as clock
        with unittest.mock.patch.object(cu.word_dialogs, "COMMANDS", frozenset({"FontDialog"})):
            launched, release, ran = self.held_word()
            launched._win.obeys = False
            launched._word_action_impl("open_dialog", command="FontDialog")
            self.assertTrue(cu.wait_for(lambda: ran == ["FontDialog"], seconds=2.0))
            launched._cancel_left_dialog = lambda: cu.Launched._cancel_left_dialog(launched, seconds=0.8)
            launched._call_com = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Word was asked"))
            began = clock.monotonic()
            with self.assertRaises(cu.Refused) as ctx:
                launched.close()
            self.assertLess(clock.monotonic() - began, 4.0)  # it tries for its time and does not wait on the call
            self.assertIn("a dialog the capture opened with FontDialog is still showing and would not close, so "
                          "Word cannot be closed from here; Word is left running", str(ctx.exception))
            self.assertTrue(launched.sent and set(launched.sent) == {(77, 9)})  # the dialog's window, never Word's

    def test_the_apartment_starts_a_call_without_waiting_for_it(self):
        import time as clock
        apartment = cu._Apartment(daemon=True)
        try:
            began = clock.monotonic()
            box = apartment.start(lambda: (clock.sleep(0.4), 7)[1])
            self.assertLess(clock.monotonic() - began, 0.3)
            self.assertEqual(box.get(timeout=5), ("ok", 7))
            failing = apartment.start(lambda: 1 / 0)
            kind, outcome = failing.get(timeout=5)
            self.assertEqual((kind, type(outcome)), ("err", ZeroDivisionError))
        finally:
            apartment.close(join_timeout=2)

    def test_the_mode_is_word_only_and_refuses_before_touching_the_app(self):
        args = type("A", (), {"app": "excel", "dialogs": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)  # nothing launched, read or pressed
        self.assertIn("Word's dialogs only", str(ctx.exception))

    def _make_nui_child(self, word, title, kids):
        ok, cancel = E("Button", "OK"), E("Button", "Cancel")
        ok.invoke = word.pressed_ok
        cancel.invoke = word.close_child
        frame = E("Group", title, rect=(120, 120, 620, 520), kids=list(kids) + [ok, cancel])
        w = E("Window", title, kids=[E("Pane", "", kids=[frame]), E("TitleBar", "")])
        w.class_name = "NUIDialog"
        return w

    def _make_tc_child(self, word, title, cats):
        pane = E("Pane", "", kids=[])
        items = []
        for cname in cats:
            it = E("ListItem", cname)
            def _sel(n=cname):
                pane.name = n
                pane.kids = list(cats[n])
            it.activate = _sel
            items.append(it)
        ok, cancel = E("Button", "OK"), E("Button", "Cancel")
        ok.invoke = word.pressed_ok
        cancel.invoke = word.close_child
        frame = E("Group", title, rect=(120, 120, 720, 520),
                  kids=[E("List", "Categories", kids=items), pane, ok, cancel])
        w = E("Window", title, kids=[E("Pane", "", kids=[frame]), E("TitleBar", "")])
        w.class_name = "NUIDialog"
        return w

    def _run(self, word, specs, req, ready=0.3):
        uia = type("U", (), {"element": lambda self, h: word.element(h)})()

        class W:
            def windows_of(self, pid):
                return word.windows()

            def close_window(self, hwnd, expected_pid=None, expected_class=None):
                if hwnd == word.CHILD:
                    word.close_child()

            def dismiss_surface(self, hwnd, element):
                word.close()
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None})()
        ctx = cu.Context("word", BUILD, set(), origin=(0, 0))
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            with unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", specs), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req):
                return cu.capture_word_options_dialogs(launched, uia, W(), ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def test_child_dialogs_categories_privacy_and_duplicate_captions(self):
        # Secret user dictionary entry raises if read (D02 T01 §34 privacy rule).
        class ForbiddenEntry(E):
            @property
            def name(self):
                raise AssertionError("user dictionary entry name must never be read")
            @name.setter
            def name(self, v):
                pass

        def forbidden_invoke():
            raise AssertionError("absent or disabled button must never be pressed")

        b_dict = E("Button", "Custom Dictionaries...")
        b_absent = E("Button", "Check Document")
        b_absent.invoke = forbidden_invoke
        b_disabled = control("Button", "Modify...", enabled=False)
        b_disabled.invoke = forbidden_invoke
        b_set_other = E("Button", "Settings...")
        b_set_other.invoke = forbidden_invoke
        b_set_target = E("Button", "Settings...")
        b_tc = E("Button", "Trust Center Settings...")

        cats = {
            "Proofing": [
                E("Group", "When correcting spelling in Microsoft Office programs", kids=[b_dict]),
                E("Group", "When correcting spelling and grammar in Word", kids=[b_absent, b_set_other]),
            ],
            "Advanced": [
                E("Group", "Cut, copy, and paste", kids=[b_set_target]),
                E("Group", "Other", kids=[b_disabled]),
            ],
            "Trust Center": [
                E("Group", "Microsoft Word Trust Center", kids=[b_tc]),
            ],
        }
        builders = {
            "dict": lambda w: self._make_nui_child(
                w, "Custom Dictionaries",
                [E("List", "Dictionary list", kids=[ForbiddenEntry("ListItem", "")]),
                 E("Button", "New...")]),
            "set": lambda w: self._make_nui_child(
                w, "Settings",
                [control("CheckBox", "Adjust sentence and word spacing automatically")]),
            "tc": lambda w: self._make_tc_child(
                w, "Trust Center",
                {"Macro Settings": [*heading("Macro Settings", control("RadioButton", "Disable VBA macros with notification"))],
                 "Protected View": [*heading("Protected View", control("CheckBox", "Enable Protected View for files originating from the Internet"))]}),
        }
        word = FakeWordOptionsDialogs(cats, builders)
        b_dict.invoke = lambda: word.open_child("dict")
        b_set_target.invoke = lambda: word.open_child("set")
        b_tc.invoke = lambda: word.open_child("tc")

        specs = (
            {"slug": "custom-dictionaries", "title": "Custom Dictionaries",
             "openedBy": "word.options.proofing.when-correcting-spelling-in-microsoft-office-programs.custom-dictionaries",
             "category": "Proofing", "group": "When correcting spelling in Microsoft Office programs",
             "button": "Custom Dictionaries...", "tabs": ()},
            {"slug": "cut-copy-paste-settings", "title": "Settings",
             "openedBy": "word.options.advanced.cut-copy-and-paste.settings",
             "category": "Advanced", "group": "Cut, copy, and paste", "button": "Settings...", "tabs": ()},
            {"slug": "trust-center", "title": "Trust Center",
             "openedBy": "word.options.trust-center.microsoft-word-trust-center.trust-center-settings",
             "category": "Trust Center", "group": "Microsoft Word Trust Center",
             "button": "Trust Center Settings...", "tabs": (),
             "categories": ("Macro Settings", "Protected View")},
        )
        req = {
            "custom-dictionaries": {"": (("New...", "button"), ("OK", "button"), ("Cancel", "button"))},
            "cut-copy-paste-settings": {"": (("Adjust sentence and word spacing automatically", "checkBox"), ("OK", "button"), ("Cancel", "button"))},
            "trust-center": {
                "Macro Settings": (("Disable VBA macros with notification", "radioButton"),),
                "Protected View": (("Enable Protected View for files originating from the Internet", "checkBox"),),
                "": (("OK", "button"), ("Cancel", "button")),
            },
        }
        records, _ctx = self._run(word, specs, req)
        by_id = {r["id"]: r for r in records}
        self.assertEqual(word.invoked, ["dict", "set", "tc"])
        self.assertEqual(word.child_cancelled, 3)
        self.assertEqual(word.cancelled, 1)
        self.assertEqual(by_id["word.dialogs.custom-dictionaries"]["openedBy"], specs[0]["openedBy"])
        self.assertEqual(by_id["word.dialogs.cut-copy-paste-settings"]["openedBy"], specs[1]["openedBy"])
        self.assertEqual(by_id["word.dialogs.trust-center"]["openedBy"], specs[2]["openedBy"])
        self.assertIn("word.dialogs.trust-center.macro-settings", by_id)
        self.assertIn("word.dialogs.trust-center.protected-view", by_id)

    def test_refuses_disabled_missing_ambiguous_unexpected_and_stuck_child(self):
        # 1. Disabled button refused without invoking.
        def boom():
            raise AssertionError("disabled button must never be invoked")
        b_dis = control("Button", "Modify...", enabled=False)
        b_dis.invoke = boom
        word = FakeWordOptionsDialogs({"Quick Access Toolbar": [b_dis]}, {})
        spec_dis = ({"slug": "mod", "title": "Modify", "openedBy": "word.options.quick-access-toolbar.modify",
                     "category": "Quick Access Toolbar", "group": None, "button": "Modify...", "tabs": ()},)
        with self.assertRaises(cu.Refused) as ctx:
            self._run(word, spec_dis, {})
        self.assertIn("disabled", str(ctx.exception))
        self.assertEqual(word.cancelled, 1)

        # 2. Ambiguous duplicate buttons in same group refused.
        b1, b2 = E("Button", "Browse..."), E("Button", "Browse...")
        word2 = FakeWordOptionsDialogs({"Save": [E("Group", "Save documents", kids=[b1, b2])]}, {})
        spec_amb = ({"slug": "br", "title": "Browse", "openedBy": "word.options.save.save-documents.browse",
                     "category": "Save", "group": "Save documents", "button": "Browse...", "tabs": ()},)
        with self.assertRaises(cu.Refused) as ctx:
            self._run(word2, spec_amb, {})
        self.assertIn("ambiguous", str(ctx.exception))
        self.assertEqual(word2.cancelled, 1)

        # 2b. Missing button refused, parent still cancelled.
        word2b = FakeWordOptionsDialogs({"Save": [E("Group", "Save documents", kids=[])]}, {})
        with self.assertRaises(cu.Refused) as ctx:
            self._run(word2b, spec_amb, {})
        self.assertIn("not found", str(ctx.exception))
        self.assertEqual(word2b.cancelled, 1)

        # 3. Unexpected child window title refused without leaking the unexpected title, child and parent still cancelled.
        b_go = E("Button", "Go...")
        word3 = FakeWordOptionsDialogs({"Add-ins": [b_go]},
                                       {"go": lambda w: self._make_nui_child(w, "secret-payroll.docx - Microsoft Word", [])})
        b_go.invoke = lambda: word3.open_child("go")
        spec_go = ({"slug": "com-add-ins", "title": "COM Add-ins", "openedBy": "word.options.add-ins.go",
                    "category": "Add-ins", "group": None, "button": "Go...", "tabs": ()},)
        with self.assertRaises(cu.Refused) as ctx:
            self._run(word3, spec_go, {})
        self.assertIn("unexpected dialog, expected 'COM Add-ins'", str(ctx.exception))
        self.assertNotIn("secret-payroll.docx", str(ctx.exception))
        self.assertEqual(word3.child_cancelled, 1)
        self.assertEqual(word3.cancelled, 1)

        # 3b. Two panes in frame (inactive pane first with identical group+button): resolver selects active category pane.
        b_inactive = E("Button", "Settings...")
        b_inactive.invoke = boom
        b_active = E("Button", "Settings...")
        word3b = FakeWordOptionsDialogs({"Advanced": [E("Group", "Cut, copy, and paste", kids=[b_active])]},
                                        {"set": lambda w: self._make_nui_child(w, "Settings", [E("Button", "Reset")])})
        b_active.invoke = lambda: word3b.open_child("set")
        # Prepend an inactive pane carrying the same group and button before the active pane when the dialog shows.
        orig_show = word3b.show
        def show_with_inactive():
            orig_show()
            word3b.dialog.kids[0].kids[0].kids.insert(
                0, E("Pane", "Proofing", kids=[E("Group", "Cut, copy, and paste", kids=[b_inactive])]))
        word3b.show = show_with_inactive
        spec_set = ({"slug": "cut-copy-paste-settings", "title": "Settings",
                     "openedBy": "word.options.advanced.cut-copy-and-paste.settings",
                     "category": "Advanced", "group": "Cut, copy, and paste", "button": "Settings...", "tabs": ()},)
        req_set = {"cut-copy-paste-settings": {"": (("Reset", "button"), ("OK", "button"), ("Cancel", "button"))}}
        recs3b, _ctx3b = self._run(word3b, spec_set, req_set)
        self.assertEqual(word3b.invoked, ["set"])
        self.assertEqual(word3b.child_cancelled, 1)
        self.assertEqual(word3b.cancelled, 1)
        self.assertTrue(any(r["id"] == "word.dialogs.cut-copy-paste-settings" for r in recs3b))

        # 4. Stuck child dialog refused, parent still cancelled.
        b_stuck = E("Button", "Rename...")
        word4 = FakeWordOptionsDialogs({"Customize Ribbon": [b_stuck]},
                                       {"ren": lambda w: self._make_nui_child(w, "Rename", [])},
                                       closes_child=False)
        b_stuck.invoke = lambda: word4.open_child("ren")
        spec_ren = ({"slug": "rename", "title": "Rename", "openedBy": "word.options.customize-ribbon.rename",
                     "category": "Customize Ribbon", "group": None, "button": "Rename...", "tabs": ()},)
        with self.assertRaises(cu.Refused) as ctx:
            self._run(word4, spec_ren, {"rename": {"": (("OK", "button"), ("Cancel", "button"))}})
        self.assertIn("could not be closed", str(ctx.exception))
        self.assertEqual(word4.cancelled, 1)

    def test_entrypoint_merge_families_and_failure_paths_keep_prior_file_intact(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
             unittest.mock.patch.object(cu, "installed_build", return_value=BUILD):
            out = Path(tmp) / "dialogs.json"
            # Seed with a minimal prior file containing one ribbon dialog and one obsolete options record.
            prior = [{"id": "word.dialogs.font", "app": "word", "kind": "dialog", "label": "Font",
                      "order": 0, "openedBy": "word.home.font.font-fontdialog", "itemCount": 0,
                      "behaviour": "Opens the Font dialog.", "source": f"uia:{BUILD}", "capturedFrom": BUILD}]
            prior_bytes = (json.dumps(prior, indent=2) + "\n").encode("utf-8")
            out.write_bytes(prior_bytes)

            b_ren = E("Button", "Rename...")
            word_ok = FakeWordOptionsDialogs({"Customize Ribbon": [b_ren]},
                                             {"ren": lambda w: self._make_nui_child(w, "Rename", [])})
            b_ren.invoke = lambda: word_ok.open_child("ren")
            sample = {name: i for i, name in enumerate(cu.word_options.SAMPLE)}
            closed = []

            def make_launched(word, sample_fn):
                class L:
                    hwnd = 5
                    proc = type("P", (), {"pid": 9})()
                    app = type("A", (), {"Version": "16.0", "Build": BUILD})()
                    exit_observation = None
                    def check_alone(self): pass
                    def language(self): return "en-US"
                    def word_action(self, action, **kw):
                        if action == "options_sample":
                            return {"sample": sample_fn()}
                        return {}
                    def close(self):
                        closed.append(1)
                return L()

            def make_win(word):
                class W:
                    def windows_of(self, pid): return word.windows()
                    def monitors(self): return [{"rect": (0, 0, 1920, 1080), "dpi": 96, "primary": True}]
                    def place(self, hwnd, monitor): pass
                    def state(self, hwnd): return {"rect": (0, 0, 1920, 1080), "client": (1920, 1080), "origin": (0, 0), "dpi": 96, "maximised": True}
                    def close_window(self, hwnd, expected_pid=None, expected_class=None):
                        if hwnd == word.CHILD: word.close_child()
                    def dismiss_surface(self, hwnd, element): word.close()
                return W()

            # 1. Changed 16-property sample refuses and leaves prior dialogs.json byte-for-byte intact.
            calls = [0]
            def changed_sample():
                calls[0] += 1
                s = dict(sample)
                if calls[0] > 1:
                    s[cu.word_options.SAMPLE[0]] = 999
                return s
            spec_ren = ({"slug": "rename", "title": "Rename", "openedBy": "word.options.customize-ribbon.rename",
                         "category": "Customize Ribbon", "group": None, "button": "Rename...", "tabs": ()},)
            req_ren = {"rename": {"": (("OK", "button"), ("Cancel", "button"))}}
            err = io.StringIO()
            with unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_ren), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu.time, "sleep"), \
                 contextlib.redirect_stderr(err):
                rc = cu.main(
                    ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_ok, changed_sample),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_ok.element(h)})(),
                    win_factory=lambda: make_win(word_ok),
                )
            self.assertEqual(rc, 1)
            self.assertIn("options are not as they were before the capture", err.getvalue())
            self.assertEqual(out.read_bytes(), prior_bytes)
            self.assertGreaterEqual(len(closed), 1)

            # 2. Unreadable sample refuses and leaves prior dialogs.json byte-for-byte intact.
            closed.clear()
            b_ren_u = E("Button", "Rename...")
            word_unreadable = FakeWordOptionsDialogs({"Customize Ribbon": [b_ren_u]},
                                                     {"ren": lambda w: self._make_nui_child(w, "Rename", [])})
            b_ren_u.invoke = lambda: word_unreadable.open_child("ren")
            err = io.StringIO()
            with unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_ren), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu.time, "sleep"), \
                 contextlib.redirect_stderr(err):
                rc = cu.main(
                    ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_unreadable, lambda: {}),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_unreadable.element(h)})(),
                    win_factory=lambda: make_win(word_unreadable),
                )
            self.assertEqual(rc, 1)
            self.assertIn("did not report the options the capture samples", err.getvalue())
            self.assertEqual(out.read_bytes(), prior_bytes)
            self.assertGreaterEqual(len(closed), 1)

            # 3. Parent cancel failure refuses and leaves prior dialogs.json byte-for-byte intact.
            closed.clear()
            b_ren2 = E("Button", "Rename...")
            word_stuck_parent = FakeWordOptionsDialogs({"Customize Ribbon": [b_ren2]},
                                                       {"ren": lambda w: self._make_nui_child(w, "Rename", [])},
                                                       closes_parent=False)
            b_ren2.invoke = lambda: word_stuck_parent.open_child("ren")
            err = io.StringIO()
            with unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_ren), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu, "BACKSTAGE_READY_SECONDS", 0.05), \
                 unittest.mock.patch.object(cu.time, "sleep"), \
                 contextlib.redirect_stderr(err):
                rc = cu.main(
                    ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_stuck_parent, lambda: dict(sample)),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_stuck_parent.element(h)})(),
                    win_factory=lambda: make_win(word_stuck_parent),
                )
            self.assertEqual(rc, 1)
            self.assertIn("Word Options could not be closed with Cancel", err.getvalue())
            self.assertEqual(out.read_bytes(), prior_bytes)
            self.assertGreaterEqual(len(closed), 1)

            # 4. Stuck child dialog through main() refuses and leaves prior dialogs.json byte-for-byte intact.
            closed.clear()
            b_ren3 = E("Button", "Rename...")
            word_stuck_child = FakeWordOptionsDialogs({"Customize Ribbon": [b_ren3]},
                                                      {"ren": lambda w: self._make_nui_child(w, "Rename", [])},
                                                      closes_child=False)
            b_ren3.invoke = lambda: word_stuck_child.open_child("ren")
            err = io.StringIO()
            with unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_ren), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu, "BACKSTAGE_READY_SECONDS", 0.05), \
                 unittest.mock.patch.object(cu.time, "sleep"), \
                 contextlib.redirect_stderr(err):
                rc = cu.main(
                    ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_stuck_child, lambda: dict(sample)),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_stuck_child.element(h)})(),
                    win_factory=lambda: make_win(word_stuck_child),
                )
            self.assertEqual(rc, 1)
            self.assertIn("could not be closed with its Cancel or Close button", err.getvalue())
            self.assertEqual(out.read_bytes(), prior_bytes)
            self.assertGreaterEqual(len(closed), 1)

            # 5. Both --merge modes in succession through main() preserve both families and hand-written fields
            #    while dropping obsolete records from the refreshed family.
            spec_ribbon = ({"slug": "bookmark", "old": True, "title": "Bookmark", "command": "BookmarkInsert",
                            "openedBy": "word.insert.links.bookmark", "tabs": ()},)
            req_both = {
                "bookmark": {"": (("OK", "button"), ("Cancel", "button"))},
                "rename": {"": (("OK", "button"), ("Cancel", "button"))},
            }
            seed = [
                {"id": "word.dialogs.bookmark", "app": "word", "kind": "dialog", "label": "Bookmark",
                 "order": 0, "openedBy": "word.insert.links.bookmark", "itemCount": 2,
                 "behaviour": "Opens Bookmark.", "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.bookmark.ok", "app": "word", "kind": "setting", "label": "OK",
                 "parent": "word.dialogs.bookmark", "order": 0, "controlType": "button",
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.bookmark.cancel", "app": "word", "kind": "setting", "label": "Cancel",
                 "parent": "word.dialogs.bookmark", "order": 1, "controlType": "button",
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.rename", "app": "word", "kind": "dialog", "label": "Rename",
                 "order": 1, "openedBy": "word.options.customize-ribbon.rename", "itemCount": 1,
                 "behaviour": "Renames item.", "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.rename.obsolete", "app": "word", "kind": "setting", "label": "Obsolete",
                 "parent": "word.dialogs.rename", "order": 0, "controlType": "button",
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
            ]
            out.write_text(json.dumps(seed, indent=2) + "\n", encoding="utf-8")
            b_ren4 = E("Button", "Rename...")
            word_m1 = FakeWordOptionsDialogs({"Customize Ribbon": [b_ren4]},
                                             {"ren": lambda w: self._make_nui_child(w, "Rename", [])})
            b_ren4.invoke = lambda: word_m1.open_child("ren")
            with unittest.mock.patch.object(cu.word_dialogs, "DIALOGS", spec_ribbon), \
                 unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "ALL_DIALOGS", spec_ribbon + spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_both), \
                 unittest.mock.patch.object(cu.word_dialogs, "validate_options_buttons", return_value=[]), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu.time, "sleep"):
                rc1 = cu.main(
                    ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_m1, lambda: dict(sample)),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_m1.element(h)})(),
                    win_factory=lambda: make_win(word_m1),
                )
            self.assertEqual(rc1, 0)
            after1 = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertEqual(after1["word.dialogs.bookmark"]["behaviour"], "Opens Bookmark.")
            self.assertEqual(after1["word.dialogs.rename"]["behaviour"], "Renames item.")
            self.assertNotIn("word.dialogs.rename.obsolete", after1)

            # Now run ordinary --dialogs --merge and verify options family + behaviours survive and obsolete ribbon drops.
            seeded2 = json.loads(out.read_text(encoding="utf-8"))
            seeded2.append({"id": "word.dialogs.bookmark.obsolete", "app": "word", "kind": "setting",
                            "label": "Obsolete", "parent": "word.dialogs.bookmark", "order": 9,
                            "controlType": "button", "source": f"uia:{BUILD}", "capturedFrom": BUILD})
            out.write_text(json.dumps(seeded2, indent=2) + "\n", encoding="utf-8")
            fresh_bm = [
                {"id": "word.dialogs.bookmark", "app": "word", "kind": "dialog", "label": "Bookmark",
                 "order": 0, "openedBy": "word.insert.links.bookmark", "itemCount": 2,
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.bookmark.ok", "app": "word", "kind": "setting", "label": "OK",
                 "parent": "word.dialogs.bookmark", "order": 0, "controlType": "button",
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
                {"id": "word.dialogs.bookmark.cancel", "app": "word", "kind": "setting", "label": "Cancel",
                 "parent": "word.dialogs.bookmark", "order": 1, "controlType": "button",
                 "source": f"uia:{BUILD}", "capturedFrom": BUILD},
            ]
            word_m2 = FakeWordOptionsDialogs({"Customize Ribbon": []}, {})
            with unittest.mock.patch.object(cu.word_dialogs, "DIALOGS", spec_ribbon), \
                 unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "ALL_DIALOGS", spec_ribbon + spec_ren), \
                 unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_both), \
                 unittest.mock.patch.object(cu.word_dialogs, "validate_options_buttons", return_value=[]), \
                 unittest.mock.patch.object(cu, "capture_word_dialogs", return_value=fresh_bm), \
                 unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
                 unittest.mock.patch.object(cu.time, "sleep"):
                rc2 = cu.main(
                    ["--app", "word", "--dialogs", "--merge", "--out", str(out)],
                    launcher=lambda _a: make_launched(word_m2, lambda: dict(sample)),
                    uia_factory=lambda: type("U", (), {"element": lambda self, h: word_m2.element(h)})(),
                    win_factory=lambda: make_win(word_m2),
                )
            self.assertEqual(rc2, 0)
            after2 = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertEqual(after2["word.dialogs.bookmark"]["behaviour"], "Opens Bookmark.")
            self.assertEqual(after2["word.dialogs.rename"]["behaviour"], "Renames item.")
            self.assertNotIn("word.dialogs.bookmark.obsolete", after2)

    def test_refuses_ambiguous_same_name_category_panes_in_all_orders(self):
        # D02 T03 §1: two same-name category panes refuse before any opener invocation in all three
        # configurations (target first, target second, target in both), cancel Word Options once, and
        # leave prior dialogs.json byte-for-byte intact through cu.main().
        spec_set = ({"slug": "cut-copy-paste-settings", "title": "Settings",
                     "openedBy": "word.options.advanced.cut-copy-and-paste.settings",
                     "category": "Advanced", "group": "Cut, copy, and paste", "button": "Settings...", "tabs": ()},)
        req_set = {"cut-copy-paste-settings": {"": (("OK", "button"), ("Cancel", "button"))}}
        sample = {name: i for i, name in enumerate(cu.word_options.SAMPLE)}
        prior = [{"id": "word.dialogs.font", "app": "word", "kind": "dialog", "label": "Font",
                  "order": 0, "openedBy": "word.home.font.font-fontdialog", "itemCount": 0,
                  "source": f"uia:{BUILD}", "capturedFrom": BUILD}]
        prior_bytes = (json.dumps(prior, indent=2) + "\n").encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp, \
             unittest.mock.patch.object(cu, "installed_build", return_value=BUILD), \
             unittest.mock.patch.object(cu, "profile_problems", return_value=[]), \
             unittest.mock.patch.object(cu.word_dialogs, "OPTIONS_DIALOGS", spec_set), \
             unittest.mock.patch.object(cu.word_dialogs, "REQUIRED", req_set), \
             unittest.mock.patch.object(cu.time, "sleep"):
            out = Path(tmp) / "dialogs.json"
            out.write_bytes(prior_bytes)

            for case in ("target-first", "target-second", "target-both"):
                invoked = []
                def forbid(c=case):
                    invoked.append(c)
                    raise AssertionError(f"opener button must never be invoked in {c}")

                def target_group():
                    btn = E("Button", "Settings...")
                    btn.invoke = forbid
                    return [E("Group", "Cut, copy, and paste", kids=[btn])]

                def other_group():
                    return [E("Group", "Editing options", kids=[control("CheckBox", "Typing replaces selected text")])]

                first_kids = target_group() if case in ("target-first", "target-both") else other_group()
                second_kids = target_group() if case in ("target-second", "target-both") else other_group()

                word = FakeWordOptionsDialogs({"Advanced": first_kids}, {})
                orig_show = word.show
                def show_two_panes(oshow=orig_show, w=word, sk=second_kids):
                    oshow()
                    w.dialog.kids[0].kids[0].kids.insert(2, E("Pane", "Advanced", kids=sk))
                word.show = show_two_panes

                closed = []
                class L:
                    hwnd = 5
                    proc = type("P", (), {"pid": 9})()
                    app = type("A", (), {"Version": "16.0", "Build": BUILD})()
                    exit_observation = None
                    def check_alone(self): pass
                    def language(self): return "en-US"
                    def word_action(self, action, **kw):
                        return {"sample": dict(sample)} if action == "options_sample" else {}
                    def close(self): closed.append(1)

                class W:
                    def windows_of(self, pid): return word.windows()
                    def monitors(self): return [{"rect": (0, 0, 1920, 1080), "dpi": 96, "primary": True}]
                    def place(self, hwnd, monitor): pass
                    def state(self, hwnd):
                        return {"rect": (0, 0, 1920, 1080), "client": (1920, 1080), "origin": (0, 0), "dpi": 96, "maximised": True}
                    def close_window(self, hwnd, expected_pid=None, expected_class=None):
                        if hwnd == word.CHILD: word.close_child()
                    def dismiss_surface(self, hwnd, element): word.close()

                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = cu.main(
                        ["--app", "word", "--dialogs", "--options-dialogs", "--merge", "--out", str(out)],
                        launcher=lambda _a: L(),
                        uia_factory=lambda: type("U", (), {"element": lambda self, h: word.element(h)})(),
                        win_factory=lambda: W(),
                    )
                self.assertEqual(rc, 1, case)
                self.assertIn("ambiguous (2 matching category panes)", err.getvalue(), case)
                self.assertEqual(invoked, [], case)
                self.assertEqual(word.cancelled, 1, case)
                self.assertEqual(out.read_bytes(), prior_bytes, case)
                self.assertEqual(len(closed), 1, case)

            # _options_part stays lazy and never reads a later sibling pane's name after finding the first match.
            class StalePane(E):
                @property
                def name(self):
                    raise cu.Gone("stale sibling")
                @name.setter
                def name(self, _v):
                    pass

            first_pane = E("Pane", "Advanced", kids=[])
            frame = E("Group", "Word Options", kids=[first_pane, StalePane("Pane", "")])
            dlg = E("Window", "Word Options", kids=[E("Pane", "", kids=[frame])])
            uia = type("U", (), {"element": lambda self, _h: dlg})()
            self.assertIs(cu._options_part(uia, 77, "Pane", "Advanced").rid, first_pane.rid)


class FakeWordOptionsDialogs(FakeWordOptions):
    """Fake Word Options whose enabled buttons open child dialogs (D02 T01 §41)."""
    CHILD = 88

    def __init__(self, categories, child_builders, closes_child=True, closes_parent=True):
        self.child_builders = child_builders
        self.closes_child = closes_child
        self.child = None
        self.child_cancelled = 0
        self.invoked = []
        super().__init__(categories, opens=True, closes=closes_parent)
        self.root.kids.extend([E("Tab", "Ribbon Tabs"), E("Pane", "Lower Ribbon")])

    def windows(self):
        wins = super().windows()
        if self.child is not None:
            wins.append(self.CHILD)
        return wins

    def element(self, hwnd):
        if hwnd == 5:
            return self.root
        if hwnd == self.DIALOG:
            return self.dialog
        if hwnd == self.CHILD and self.child is not None:
            return self.child
        raise KeyError(hwnd)

    def open_child(self, key):
        self.invoked.append(key)
        self.child = self.child_builders[key](self)

    def close_child(self):
        if self.closes_child:
            self.child_cancelled += 1
            self.child = None


class MenuEl(E):
    """An element of a fake menu (D02 T01 §35): it can be disabled, carry a tick and open a submenu. `tick` is the
    raw toggle state, "?" for one that cannot be read; `expands` is called with the element and True or False."""

    def __init__(self, ctype, name="", cls="", kids=(), enabled=True, tick=None, expands=None, hwnd=0,
                 rect=(0, 0, 10, 10), key=""):
        super().__init__(ctype, name, key=key, cls=cls, rect=rect, kids=kids, toggle=tick is not None)
        self.is_enabled, self.tick, self.expands, self.native_window = enabled, tick, expands, hwnd

    def pattern(self, name):
        return object() if name == "expand" and self.expands is not None else None

    def toggle_state(self):
        return None if self.tick == "?" else self.tick

    def expand(self):
        self.expands(self, True)

    def collapse(self):
        self.expands(self, False)


class Secret(MenuEl):
    """An element of a menu whose name is this PC's data (a colour last used, a clipboard entry, an author): it
    counts how often its name is read, and a capture must count none."""

    @property
    def name(self):
        self.__dict__["seen"] = self.__dict__.get("seen", 0) + 1
        return self.__dict__["text"]

    @name.setter
    def name(self, value):
        self.__dict__["text"] = value

    def read(self):
        return self.__dict__.get("seen", 0)


class COMError(Exception):
    """What comtypes raises for an element that is gone; the capture tells it by its name."""


class FakeWordMenus:
    """Word with the capture's own document, its context menus and mini toolbars built from the hand-written
    lists, and a comment card (D02 T01 §35). A menu is a window of its own, a mini toolbar another, an open submenu
    a third; a selected picture or shape brings the Layout Options window, which is none of the menu's. Logs every
    request for a menu, every submenu opened, and where Escape went."""
    ROOT, MENU, BAR, SUB, LAYOUT, PAGE, SUB_DEEP = 5, 88, 89, 90, 91, 77, 92

    def __init__(self, lost=(), proofing_first=True, drift=(), expand_fails=(), stuck=None, unread_tick=None,
                 stranger=None, bar_at_spelling=False, card=True, closes=True, required=None,
                 suggestion_shape="good", suggestion_expand_fails=(), spelling_auto_open=True,
                 proofing_expandable=True):
        wm = cu.word_menus
        self.required = required or wm.REQUIRED
        self.lost, self.drift, self.expand_fails = set(lost), set(drift), set(expand_fails)
        self.proofing_first, self.stuck, self.unread_tick, self.stranger = proofing_first, stuck, unread_tick, stranger
        self.bar_at_spelling, self.closes = bar_at_spelling, closes
        self.suggestion_shape = suggestion_shape
        self.suggestion_expand_fails = set(suggestion_expand_fails)
        self.spelling_auto_open = spelling_auto_open
        self.proofing_expandable = proofing_expandable
        self.suggestion_opens = 0
        self.actions, self.clicks, self.escapes, self.opened, self.pressed = [], [], [], [], []
        self.asked, self.shown, self.secrets = {}, 0, []
        self.target = self.spec = self.menu_top = self.bar_top = self.sub = self.sub_deep = None
        self.open = self.document = False
        self.elements_asked = []
        self.opener = Secret("Button", "More thread actions of A. Author", expands=self.card)
        persona = Secret("Button", "A. Author", cls=wm.PERSONA_CLASS, expands=lambda el, on: self.pressed.append("persona"))
        self.secrets += [self.opener, persona]
        thread = MenuEl("TreeItem", kids=[
            MenuEl("ToolBar", kids=[persona, self.opener, MenuEl("Button"), MenuEl("Button", tick=0)]),
            self.secret("TreeItem", "What A. Author wrote", kids=[self.secret("Edit", "A note")])])
        margin = MenuEl("Group", kids=[MenuEl("Group", kids=[MenuEl("Pane", kids=[MenuEl("Group", kids=(
            [thread] if card else []))])])])
        self.page = MenuEl("Document", "The capture's document", cls="_WwG", hwnd=self.PAGE, kids=[
            MenuEl("Group", kids=[MenuEl("Pane", kids=[MenuEl("Group", kids=[MenuEl("Button")])])]),
            MenuEl("Custom", kids=[self.secret("Edit", "Plain words here."), margin])])
        self.root = MenuEl("Window", "Document2 - Word", kids=[
            MenuEl("Pane", cls="MsoCommandBarDock"),
            MenuEl("Pane", cls="_WwF", kids=[MenuEl("Pane", cls="_WwB", kids=[self.page])])])

    def secret(self, ctype, name, **kw):
        made = Secret(ctype, name, **kw)
        self.secrets.append(made)
        return made

    # ---- what the capture asks of Word
    def word_action(self, action, **kw):
        self.actions.append((action, kw.get("kind")))
        if action == "menus_document":
            self.document = True
        elif action == "menus_target":
            if self.open:
                raise AssertionError("a selection was made while a menu was open")
            self.target = kw["kind"]
            self.spec = next(c for c in cu.word_menus.CONTEXTS if c["select"] == self.target)
            return {"hwnd": self.ROOT, "rect": [300, 400, 40, 20]}
        elif action == "close_fixture":
            self.document = False
        return {"hwnd": self.ROOT}

    def element(self, hwnd):
        self.elements_asked.append(hwnd)
        return {self.ROOT: self.root, self.MENU: self.menu_top, self.BAR: self.bar_top,
                self.SUB: MenuEl("Menu", cls="Net UI Tool Window"),
                self.SUB_DEEP: MenuEl("Menu", cls="Net UI Tool Window")}[hwnd]

    def windows(self, class_name=None):
        layout = [self.LAYOUT] if self.target in ("picture", "shape") else []
        if class_name is not None:
            return layout if class_name == "NUIDialog" else []
        return ([self.ROOT] + layout + ([self.MENU] if self.open else [])
                + ([self.BAR] if self.open and self.bar_top is not None else [])
                + ([self.SUB] if self.sub else [])
                + ([self.SUB_DEEP] if self.sub_deep else []))

    def right_click(self, hwnd, x, y):
        self.clicks.append((hwnd, x, y))
        if self.spec.get("card"):
            raise AssertionError("the comment's menu is the card's own, never asked for over the text")
        self.ask()

    def card(self, el, on):
        if on:
            self.ask()
        else:
            self.open = False

    def dismiss(self, hwnd):
        self.escapes.append(hwnd)
        if self.closes:
            self.open, self.sub, self.sub_deep = False, None, None

    # ---- the menus
    def ask(self):
        slug = self.spec["slug"]
        self.asked[slug] = self.asked.get(slug, 0) + 1
        if (slug, self.asked[slug]) in self.lost:
            return  # the request was not taken: nothing opens
        self.shown += 1
        self.build(slug, self.asked[slug])
        self.open, self.sub_deep = True, None
        if not (self.spelling_auto_open and slug == "spelling-error"):
            self.sub = None

    def item(self, entry, slug, nth, group):
        wm = cu.word_menus
        label, ctype, flags = entry[0], entry[1], set(entry[2:])
        enabled = "disabled" not in flags
        if (slug, nth, label) in self.drift:
            enabled = not enabled
        tick = (1 if "checked" in flags else 0) if flags & {"checked", "unchecked"} else None
        if label == self.unread_tick:
            tick = "?"
        if ctype == "editBox":
            return MenuEl("Edit", label, cls="NetUISearchBoxTextbox", key="")
        if ctype == "gallery":
            entries = [self.secret("ListItem", "What the clipboard of this PC holds")]
            return MenuEl("Menu", label, cls=wm.GALLERY_CLASS, kids=[MenuEl("Group", label, kids=entries)])
        if ctype == "galleryItem":
            return MenuEl("ListItem", label, enabled=enabled)
        if ctype == "splitButton":
            inner = self.secret("MenuItem", f"{label} last used on this PC", tick=0)
            made = MenuEl("SplitButton", label, enabled=enabled, expands=self.submenu,
                          kids=[inner, MenuEl("Button", label)])
        elif ctype == "menu":
            exp = self.submenu if (self.proofing_expandable or label not in wm.WORDS) else None
            made = MenuEl("MenuItem", label, cls="NetUIAnchor", enabled=enabled, expands=exp)
        else:
            made = MenuEl("MenuItem", label, enabled=enabled, tick=tick, key=f"Alt, {label[0]}")
        made.group = group
        return made

    def build(self, slug, nth):
        wm, wanted = cu.word_menus, self.required[slug]
        entries = list(wanted["menu"])
        if self.proofing_first and self.shown == 1:  # the first menu of a session, while the proofing tools load
            entries = [("Proofing", "button") if e[0] == "Synonyms" else e for e in entries]
        if self.spec.get("card"):
            box = MenuEl("Group", cls=wm.CARD_MENU_CLASS, kids=[self.item(e, slug, nth, None) for e in entries])
            frame = MenuEl("Menu", cls=wm.FRAME_CLASS, kids=[box])
        else:
            first = [self.item(entries[0], slug, nth, None)] if entries[0][1] == "editBox" else []
            rest = entries[len(first):]
            half = (len(rest) + 1) // 2
            groups = []
            for part in (rest[:half], rest[half:]):
                kids = [self.item(e, slug, nth, None) for e in part]
                if kids:
                    groups.append(MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=kids))
                    for kid in kids:
                        kid.group = groups[-1].kids  # where a split button's submenu opens: beside it
            if self.stranger == slug:
                groups.append(MenuEl("Group", " ", kids=[MenuEl("Slider", "Zoom")]))
            y = 427  # where things stand: the search box, then each group with a strip above its first item
            for edit in first:
                edit.rect, y = (307, y, 495, y + 18), y + 27
            for group in groups:
                for n, kid in enumerate(group.kids):
                    kid.rect = (302, y + 3 + 28 * n, 522, y + 31 + 28 * n)
                group.rect = (302, y, 522, y + 3 + 28 * len(group.kids))
                y = group.rect[3]
            box = MenuEl("Menu", cls=wm.MENU_CLASS, kids=first + groups)
            frame = MenuEl("Menu", "Context Menu", cls=wm.FRAME_CLASS, kids=[MenuEl("Pane", kids=[box])])
            if self.spelling_auto_open and slug == "spelling-error" and self.proofing_expandable:
                sp_el = next((k for g in groups for k in g.kids if k.__dict__.get("name") == "Spelling"
                              or k.name == "Spelling"), None)
                if sp_el is not None:
                    self._attach_proofing_frame(sp_el, slug, "Spelling")
                    self.sub = "Spelling"
        self.menu_top = MenuEl("Menu", cls="Net UI Tool Window", rect=(300, 420, 524, 900), kids=[frame])
        self.bar_top = None
        tools = wanted.get("toolbar") or ((("Bold", "toggleButton", "unchecked"),)
                                          if self.bar_at_spelling and slug == "spelling-error" else None)
        if tools:
            self.bar_top = MenuEl("ToolBar", cls="Net UI Tool Window", rect=(300, 340, 700, 407), kids=[
                MenuEl("ToolBar", cls=wm.FRAME_CLASS, kids=[self.secret("Group", "MiniBar", kids=[
                    self.tool(e, n) for n, e in enumerate(tools)])])])

    def tool(self, entry, n):
        label, ctype, flags = entry[0], entry[1], set(entry[2:])
        tick = (1 if "checked" in flags else 0) if flags & {"checked", "unchecked"} else None
        if label == self.unread_tick:
            tick = "?"
        rect = (306 + 24 * n, 344, 328 + 24 * n, 368)
        if ctype == "comboBox":
            return self.secret("ComboBox", "Aptos, the font chosen on this PC", rect=rect,
                               kids=[self.secret("Edit", "Aptos"), MenuEl("Button", "Open")])
        if ctype == "menu":
            return self.secret("MenuItem", "", cls="NetUIAnchor", rect=rect,
                               kids=[self.secret("MenuItem", f"{label} Orange, Accent 2")])
        if ctype == "splitButton":
            return MenuEl("SplitButton", label, tick=tick, rect=rect, enabled="disabled" not in flags,
                          kids=[self.secret("Button", f"{label} Red"), MenuEl("MenuItem", "More Options")])
        return MenuEl("Button", label + " ", tick=tick, rect=rect, enabled="disabled" not in flags)

    def _attach_proofing_frame(self, el, slug, label):
        wm = cu.word_menus
        if label == "Spelling":
            s1 = self.secret("SplitButton", "mispelled-suggestion-1", expands=self.suggestion_submenu,
                             rect=(524, 423, 744, 451))
            s2 = self.secret("SplitButton", "mispelled-suggestion-2", expands=self.suggestion_submenu,
                             rect=(524, 451, 744, 479))
            g0 = MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=[s1, s2], rect=(524, 420, 744, 479))
            s1.group = s2.group = g0.kids
            cmd_entries = [e for e in self.required[slug].get("submenus", {}).get(label, ())
                           if e[0] != wm.WORDS[label]["word_label"]]
            c_kids = [self.item(e, slug, 0, None) for e in cmd_entries]
            for n, ck in enumerate(c_kids):
                ck.rect = (524, 482 + 28 * n, 744, 510 + 28 * n)
            g1 = MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=c_kids,
                        rect=(524, 479, 744, 482 + 28 * len(c_kids)))
            box = MenuEl("Menu", cls=wm.MENU_CLASS, kids=[g0, g1])
        else:
            if slug in ("header", "footer"):
                w_kids = [self.secret("MenuItem", "(No Suggestions)", enabled=False, rect=(524, 423, 744, 451))]
                g0_end = 451
            else:
                w1 = self.secret("ListItem", "secret-synonym-1", rect=(524, 423, 744, 451))
                w2 = self.secret("ListItem", "secret-synonym-2", rect=(524, 451, 744, 479))
                w_kids = [w1, w2]
                g0_end = 479
            g0 = MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=w_kids, rect=(524, 420, 744, g0_end))
            cmd_entries = [e for e in self.required[slug].get("submenus", {}).get(label, ())
                           if e[0] != wm.WORDS[label]["word_label"]]
            c_kids = [self.item(e, slug, 0, None) for e in cmd_entries]
            for n, ck in enumerate(c_kids):
                ck.rect = (524, g0_end + 3 + 28 * n, 744, g0_end + 31 + 28 * n)
            g1 = MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=c_kids,
                        rect=(524, g0_end, 744, g0_end + 3 + 28 * len(c_kids)))
            box = MenuEl("Menu", cls=wm.MENU_CLASS, kids=[g0, g1])
        el.frame = MenuEl("Menu", label, cls=wm.FRAME_CLASS, kids=[MenuEl("Pane", kids=[box])])
        el.kids.append(el.frame)

    def suggestion_submenu(self, el, on):
        wm = cu.word_menus
        if not on:
            if getattr(el, "frame", None) is not None:
                el.group.remove(el.frame)
                el.frame = None
            self.sub_deep = None
            return
        self.suggestion_opens += 1
        if self.suggestion_opens in self.suggestion_expand_fails:
            self.open = False
            raise COMError("element not available")
        if self.suggestion_shape == "good":
            nested = self.required["spelling-error"].get("nested_submenus", {}).get(("Spelling", "Spelling Suggestion"), ())
            kids = [self.item(e, "spelling-error", 0, None) for e in nested]
            for n, k in enumerate(kids):
                k.rect = (744, 423 + 28 * n, 964, 451 + 28 * n)
            groups = [MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=kids,
                             rect=(744, 420, 964, 423 + 28 * len(kids)))]
        elif self.suggestion_shape == "unexpected_plain":
            kids = [self.secret("MenuItem", f"Unexpected Word {n}", rect=(744, 423 + 28 * n, 964, 451 + 28 * n))
                    for n in range(3)]
            groups = [MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=kids, rect=(744, 420, 964, 507))]
        else:
            kids = [
                self.secret("ListItem", "Dynamic Entry", rect=(744, 423, 964, 451)),
                self.secret("MenuItem", "Read Aloud", rect=(744, 451, 964, 479)),
                self.secret("MenuItem", "Change All", rect=(744, 479, 964, 507)),
                self.secret("MenuItem", "Add to AutoCorrect", rect=(744, 507, 964, 535)),
            ]
            groups = [MenuEl("Group", " ", cls="NetUITWMenuItemGroup", kids=kids, rect=(744, 420, 964, 535))]
        box = MenuEl("Menu", cls=wm.MENU_CLASS, kids=groups)
        el.frame = MenuEl("Menu", "", cls=wm.FRAME_CLASS, kids=[MenuEl("Pane", kids=[box])])
        at = next(n for n, k in enumerate(el.group) if k.__dict__ is el.__dict__)
        el.group.insert(at + 1, el.frame)
        self.sub_deep = "Spelling Suggestion"

    def submenu(self, el, on):
        wm, label = cu.word_menus, el.name
        if not on:
            if self.stuck == label:
                return
            if getattr(el, "frame", None) is not None:
                (el.group if el.control_type == "SplitButton" else el.kids).remove(el.frame)
                el.frame = None
            self.sub = None
            return
        self.opened.append((self.spec["slug"], label))
        if (label, sum(1 for o in self.opened if o == (self.spec["slug"], label))) in self.expand_fails:
            self.open = False  # Word closed the menu by itself: its elements are gone
            raise COMError("element not available")
        if label in wm.WORDS:
            self._attach_proofing_frame(el, self.spec["slug"], label)
            self.sub = label
            return
        fixed = self.required[self.spec["slug"]].get("submenus", {}).get(label)
        if fixed is None:  # a submenu that holds this PC's data: synonyms, recent links
            kids = [self.secret("ListItem", "A recent document of this PC")]
        else:
            kids = [self.item(e, self.spec["slug"], 0, None) for e in fixed]
        if any(k.control_type == "ListItem" for k in kids):
            inside = [MenuEl("Menu", label, cls=wm.GALLERY_CLASS, kids=[MenuEl("Group", " ", kids=kids)])]
        else:
            box = MenuEl("Menu", cls=wm.MENU_CLASS, kids=[MenuEl("Group", " ", kids=kids)])
            inside = [MenuEl("Pane", kids=[box])]
        el.frame = MenuEl("Menu", label, cls=wm.FRAME_CLASS, kids=inside)
        if el.control_type == "SplitButton":  # beside the split button, in its group
            at = next(n for n, k in enumerate(el.group) if k.__dict__ is el.__dict__)  # a walk gives wrappers
            el.group.insert(at + 1, el.frame)
        else:
            el.kids.append(el.frame)
        self.sub = label

    def reads(self):
        return sum(s.read() for s in self.secrets)


class WordMenus(unittest.TestCase):
    """The --menus capture against a fake Word (D02 T01 §35)."""

    def run_capture(self, word, ready=0.3, origin=(0, 0)):
        uia = type("U", (), {"element": lambda self, h: word.element(h)})()

        class W:
            def windows_of(self, pid, class_name=None):
                return word.windows(class_name)

            def right_click(self, hwnd, x, y):
                word.right_click(hwnd, x, y)

            def dismiss_surface(self, hwnd, element=None):
                word.dismiss(hwnd)
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 9})(), "check_alone": lambda self: None,
                                  "word_action": lambda self, action, **kw: word.word_action(action, **kw)})()
        ctx = cu.Context("word", BUILD, set(), origin=origin)
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            return cu.capture_word_menus(launched, uia, W(), ctx, ready=ready), ctx
        finally:
            cu.time.sleep = real_sleep

    def refused(self, word, *said):
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        for text in said:
            self.assertIn(text, str(ctx.exception))
        # whatever went wrong, the menu is closed and the capture's document is closed unsaved
        self.assertEqual((word.open, word.sub, word.document), (False, None, False))
        self.assertEqual(word.actions[-1], ("close_fixture", None))
        return str(ctx.exception)

    def test_every_context_is_recorded_with_its_menu_its_submenus_and_its_mini_toolbar(self):
        wm, word = cu.word_menus, FakeWordMenus()
        records, ctx = self.run_capture(word)
        cu.word_menus_check(records)
        self.assertEqual(ci.check_word_menus(wm.WORD_INVENTORY / "menus.json", records), [])
        by_id = {r["id"]: r for r in records}
        self.assertEqual([r["id"] for r in records if r["kind"] == "contextMenu"],
                         [wm.menu_id(c) for c in wm.CONTEXTS])
        self.assertEqual(sum(1 for r in records if r["kind"] == "miniToolbar"), 9)
        table = [(r["id"][len("word.menus.table."):], r["controlType"]) for r in records
                 if r["kind"] == "menuItem" and r["parent"] in ("word.menus.table", "word.menus.table.insert")]
        self.assertEqual(table[:4], [("type-to-search-and-use-the-up-and-down-arrow-keys-to-navigate", "editBox"),
                                     ("cut", "button"), ("copy", "button"), ("paste-options", "gallery")])
        self.assertIn(("separator", "separator"), table)  # the line between two groups is recorded,
        line = by_id["word.menus.table.separator"]  # with the strip its group keeps free above its first item
        self.assertEqual((line["bounds"]["x"], line["bounds"]["width"], line["bounds"]["height"]), (2, 220, 3))
        above = next(r for r in records if r.get("parent") == "word.menus.table" and r["order"] == line["order"] - 1)
        self.assertEqual(line["bounds"]["y"], above["bounds"]["y"] + above["bounds"]["height"])
        self.assertEqual([t[0] for t in table if t[0].startswith("insert.")], [
            "insert.insert-columns-to-the-left", "insert.insert-columns-to-the-right", "insert.insert-rows-above",
            "insert.insert-rows-below", "insert.insert-cells"])
        # a submenu beside its split button and a gallery submenu are read as one under its item is
        self.assertEqual([r["label"] for r in records if r.get("parent") == "word.menus.shape.bring-to-front"],
                         ["Bring to Front", "Bring Forward", "Bring in Front of Text"])
        wrap = [r for r in records if r.get("parent") == "word.menus.picture.wrap-text"]
        self.assertEqual((wrap[0]["label"], wrap[0]["controlType"]), ("In Line with Text", "galleryItem"))
        self.assertIs(by_id["word.menus.picture.wrap-text.edit-wrap-points"]["enabled"], False)
        self.assertIs(by_id["word.menus.shape.wrap-text.move-with-text"]["checked"], True)
        # states: a disabled item, a tick, a toggle, the selection the menu was opened over
        self.assertIs(by_id["word.menus.text-caret.cut"]["enabled"], False)
        self.assertNotIn("enabled", by_id["word.menus.text-selected.cut"])
        self.assertNotIn("enabled", by_id["word.menus.text-caret.paste-options"])
        self.assertIs(by_id["word.menus.tracked-change.track-changes"]["checked"], False)
        self.assertIs(by_id["word.menus.hyperlink.mini-toolbar.underline"]["checked"], True)
        self.assertEqual(by_id["word.menus.footer"]["condition"], "the caret stands in the page footer")
        # a control with no name of its own is named by its place; an item keeps its access key
        bar = [r["label"] for r in records if r.get("parent") == "word.menus.shape.mini-toolbar"]
        self.assertEqual(bar, ["Style", "Fill", "Outline"])
        self.assertEqual(by_id["word.menus.text-selected.cut"]["keytip"], "C")
        # places: everything of a context from one corner, the menu's, so a child's place in its parent is the
        # difference of the two (the toolbar stands 80 above the menu here, and Bold 4 below the toolbar's top)
        self.assertEqual(by_id["word.menus.text-selected"]["bounds"], {"x": 0, "y": 0, "width": 224, "height": 480})
        self.assertEqual(by_id["word.menus.text-selected.mini-toolbar"]["bounds"],
                         {"x": 0, "y": -80, "width": 400, "height": 67})
        self.assertEqual(by_id["word.menus.text-selected.mini-toolbar.bold"]["bounds"],
                         {"x": 150, "y": -76, "width": 22, "height": 24})
        # how the menus were asked for and closed
        self.assertEqual(word.actions[0], ("menus_document", None))
        self.assertEqual(word.actions[-1], ("close_fixture", None))
        self.assertTrue(all(click == (FakeWordMenus.PAGE, 320, 410) for click in word.clicks))
        self.assertEqual(set(word.opened), {("text-selected", "Synonyms"), ("text-caret", "Synonyms"),
                                            ("table", "Synonyms"), ("table", "Insert"),
                                            ("picture", "Change Picture"), ("picture", "Wrap Text"),
                                            ("shape", "Bring to Front"), ("shape", "Send to Back"),
                                            ("shape", "Wrap Text"), ("header", "Synonyms"),
                                            ("footer", "Synonyms"), ("hyperlink", "Synonyms")})
        # Proofing submenus: Spelling + Spelling Suggestion's 4 child commands, and Synonyms across all 6 contexts.
        sp_kids = [r for r in records if r.get("parent") == "word.menus.spelling-error.spelling"]
        self.assertEqual([(r["label"], r["controlType"]) for r in sp_kids], [
            ("Spelling Suggestion", "splitButton"), (wm.SEPARATOR, "separator"),
            ("Add to Dictionary", "button"), ("Ignore All", "button"), ("See More", "button"),
        ])
        sug_kids = [r for r in records if r.get("parent") == "word.menus.spelling-error.spelling.spelling-suggestion"]
        self.assertEqual([(r["label"], r["controlType"], r["order"], r.get("enabled"), r.get("idMso"))
                          for r in sug_kids], [
            ("Read Aloud", "button", 0, None, "ReadAloud"),
            ("Change All", "button", 1, None, None),
            ("Add to AutoCorrect", "button", 2, None, None),
            ("AutoCorrect Options...", "button", 3, None, "AutoCorrect"),
        ])
        for slug, expect_disabled in (("text-selected", False), ("text-caret", False), ("table", False),
                                      ("header", True), ("footer", True), ("hyperlink", False)):
            syn_kids = [r for r in records if r.get("parent") == f"word.menus.{slug}.synonyms"]
            self.assertEqual([(r["label"], r["controlType"]) for r in syn_kids], [
                ("Synonym Suggestions", "gallery"), (wm.SEPARATOR, "separator"), ("Thesaurus...", "button"),
            ], slug)
            self.assertEqual(syn_kids[0].get("enabled") is False, expect_disabled, slug)
            self.assertEqual(syn_kids[2].get("idMso"), "Thesaurus", slug)
        self.assertEqual((word.open, word.sub, word.sub_deep, word.document), (False, None, None, False))
        self.assertNotIn(FakeWordMenus.LAYOUT, word.elements_asked + word.escapes)
        self.assertIn("menus: 11 contexts, 9 with a mini toolbar", ctx.notes)

    def test_proofing_suggestion_unexpected_arrangement_recorded_closed_with_zero_reads(self):
        for shape in ("unexpected_plain", "non_plain"):
            word = FakeWordMenus(suggestion_shape=shape)
            records, _ = self.run_capture(word)
            self.assertEqual(word.reads(), 0, shape)
            sug = next(r for r in records if r["id"] == "word.menus.spelling-error.spelling.spelling-suggestion")
            self.assertEqual(sug["controlType"], "splitButton", shape)
            self.assertNotIn("itemCount", sug, shape)
            self.assertEqual([r for r in records if r.get("parent") == sug["id"]], [], shape)
            # Publishing check still refuses a closed Spelling Suggestion against the verified build contract.
            with self.assertRaises(cu.Refused) as ctx:
                cu.word_menus_check(records)
            self.assertIn("under Spelling > Spelling Suggestion", str(ctx.exception))

    def test_proofing_suggestion_rebuilding_is_retried_with_zero_word_reads(self):
        word = FakeWordMenus(suggestion_expand_fails={1})
        records, ctx = self.run_capture(word)
        cu.word_menus_check(records)
        self.assertEqual(word.reads(), 0)
        self.assertEqual(word.asked["spelling-error"], 3)
        sug_kids = [r for r in records if r.get("parent") == "word.menus.spelling-error.spelling.spelling-suggestion"]
        self.assertEqual([r["label"] for r in sug_kids], [
            "Read Aloud", "Change All", "Add to AutoCorrect", "AutoCorrect Options...",
        ])
        self.assertTrue(any("the Spelling error context was asked for 3 times" in n for n in ctx.notes))

    def test_proofing_submenu_unavailable_expansion_is_refused(self):
        word = FakeWordMenus(proofing_expandable=False)
        self.refused(word, "Synonyms of the Text, a word selected context menu does not open a submenu")
        self.assertEqual(word.reads(), 0)

    def test_no_name_that_is_this_pcs_is_read_and_nothing_is_pressed(self):
        word = FakeWordMenus()
        self.run_capture(word)
        # the comment card's names, the clipboard's entries, the inner buttons of split buttons, the combo boxes'
        # edits and the unnamed drop-downs of the toolbars, the document's own text: each counts its reads
        self.assertGreater(len(word.secrets), 200)
        self.assertEqual(word.reads(), 0)
        self.assertEqual(word.pressed, [])  # the author's picture offers a menu too, and is passed over
        # no submenu that holds data was opened: only those the list names as fixed
        named = {(c["slug"], label) for c in cu.word_menus.CONTEXTS for label in c["submenus"]}
        self.assertLessEqual(set(word.opened), named)

    def test_the_first_menu_of_a_session_is_not_the_record_and_is_not_passed_over_in_silence(self):
        word = FakeWordMenus()
        records, ctx = self.run_capture(word)
        labels = [r["label"] for r in records if r.get("parent") == "word.menus.text-selected"]
        self.assertIn("Synonyms", labels)
        self.assertNotIn("Proofing", labels)
        self.assertEqual(word.asked["text-selected"], 3)  # the first differed: two more agreed
        self.assertEqual(word.asked["text-caret"], 2)
        self.assertIn("menus: the Text, a word selected context was asked for 3 times before two readings in a "
                      "row agreed", ctx.notes)

    def test_a_menu_word_did_not_open_or_closed_by_itself_is_asked_for_again(self):
        # the request was not taken twice (asked once more at once, then as a lost reading), and Word closed the
        # menu while a submenu was being opened
        word = FakeWordMenus(lost={("table", 1), ("table", 2), ("hyperlink", 2)}, expand_fails={("Wrap Text", 1)})
        records, ctx = self.run_capture(word)
        cu.word_menus_check(records)
        self.assertEqual((word.asked["table"], word.asked["hyperlink"], word.asked["picture"]), (4, 3, 3))
        self.assertTrue(any("the Picture context was asked for 3 times" in n for n in ctx.notes))
        self.assertEqual((word.open, word.sub), (False, None))

    def test_a_menu_that_never_opens_or_never_agrees_refuses_the_capture(self):
        word = FakeWordMenus(lost={("table", n) for n in range(1, 40)})
        self.refused(word, "the Table cell context menu did not open with its mini toolbar and settle", "in each "
                     "of 6 tries; nothing is published")
        self.assertEqual(word.asked["table"], 12)  # each try asks once more when nothing shows
        word = FakeWordMenus(drift={("footer", n, "Cut") for n in (1, 3, 5)})
        said = self.refused(word, "the Footer context was not the same at two readings in a row in 6 tries",
                            "the menu: Cut (button)")
        self.assertIn("Cut (button, disabled)", said)
        self.assertEqual(word.asked["footer"], 6)

    def test_what_the_list_does_not_allow_refuses_the_capture_and_leaves_word_closed(self):
        self.refused(FakeWordMenus(stranger="hyperlink"), "the Hyperlink menu holds a Slider", "it is not passed over")
        self.refused(FakeWordMenus(unread_tick="Track Changes"),
                     "whether Track Changes of the Tracked change menu is ticked could not be read")
        self.refused(FakeWordMenus(unread_tick="Bold"),
                     "whether Bold of the Text, a word selected mini toolbar is on could not be read")
        self.refused(FakeWordMenus(bar_at_spelling=True), "the Spelling error context menu shows a mini toolbar, and "
                     "scripts/lib/word_menus.py says it shows none")
        self.refused(FakeWordMenus(card=False), "the comment's card was not found in the document's margin")
        self.refused(FakeWordMenus(stuck="Insert"), "the Insert submenu of the Table cell context menu could not "
                     "be closed again")
        required = copy.deepcopy(cu.word_menus.REQUIRED)
        required["header"]["menu"] = tuple(e for e in required["header"]["menu"] if e[0] != "Translate")
        said = self.refused(FakeWordMenus(required=required), "the Header context does not show Translate (button) in "
                            "its menu", "it was not captured whole")
        self.assertIn("scripts/lib/word_menus.py says it must", said)
        required = copy.deepcopy(cu.word_menus.REQUIRED)
        required["table"]["submenus"]["Insert"] = required["table"]["submenus"]["Insert"][:-1]
        self.refused(FakeWordMenus(required=required), "the Table cell context does not show Insert Cells... "
                     "(button) under Insert")
        required = copy.deepcopy(cu.word_menus.REQUIRED)
        required["shape"]["menu"] = tuple((e[0], e[1], "disabled") if e[0] == "Wrap Text" else e
                                          for e in required["shape"]["menu"])
        self.refused(FakeWordMenus(required=required), "Wrap Text of the Shape context menu is disabled, and "
                     "scripts/lib/word_menus.py says its submenu holds fixed choices")

    def test_a_menu_that_cannot_be_closed_refuses_and_nothing_else_is_asked(self):
        word = FakeWordMenus(closes=False)
        with self.assertRaises(cu.Refused) as ctx:
            self.run_capture(word)
        self.assertIn("the Text, a word selected context menu could not be closed with Escape; Word is left as it "
                      "is and nothing is published", str(ctx.exception))
        self.assertEqual(word.asked, {"text-selected": 1})
        self.assertEqual(word.actions[-1], ("close_fixture", None))

    def test_the_layout_comparison_reads_a_menus_places_as_it_reads_any_parents(self):
        # scripts/check-layout.py takes a child's place in its parent as the difference of their bounds. A product
        # built to the inventory, captured in its own window's coordinates, must compare clean for a menu's items,
        # for the mini toolbar under its menu and for the toolbar's controls: one origin for a whole context.
        spec = importlib.util.spec_from_file_location("check_layout_for_menus", SCRIPTS / "check-layout.py")
        cl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cl)
        records, _ = self.run_capture(FakeWordMenus())
        by_id, children = cl.inventory_layout.index({"word/menus.json": records})
        built = copy.deepcopy(records)
        for rec in built:  # the same menus, shown somewhere else on the screen
            if "bounds" in rec:
                rec["bounds"]["x"] += 640
                rec["bounds"]["y"] += 360
        for parent in ("word.menus.text-selected", "word.menus.text-selected.mini-toolbar",
                       "word.menus.shape.mini-toolbar", "word.menus.table.insert"):
            findings, paired = cl.compare(parent, by_id, children, built)
            self.assertEqual(findings, [], parent)
            self.assertEqual(paired, len(children[parent]), parent)
        moved = copy.deepcopy(built)
        next(r for r in moved if r["id"] == "word.menus.text-selected.mini-toolbar.bold")["bounds"]["y"] += 9
        findings, _ = cl.compare("word.menus.text-selected.mini-toolbar", by_id, children, moved)
        self.assertEqual([(kind, rid) for kind, rid, _ in findings],
                         [("moved", "word.menus.text-selected.mini-toolbar.bold")])

    def test_a_capture_outside_the_capture_profile_records_no_place_and_is_not_published(self):
        records, captured = self.run_capture(FakeWordMenus(), origin=None)
        self.assertFalse(any(key in r for r in records for key in ("bounds", "captureProfile", "size")))
        with self.assertRaises(cu.Refused) as ctx:
            cu.word_menus_check(records)
        self.assertIn("word.menus.text-selected: no bounds, so where it stands is not recorded", str(ctx.exception))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "menus.json"
            code, _, err = self.run_main(out, lambda *a: (records, ["the window moved"], captured), merge=False)
            self.assertEqual((code, out.exists()), (1, False))
            self.assertIn("no bounds", err)

    def run_main(self, out, capture, merge=True):
        launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--menus", "--out", str(out)] + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        return code, stdout.getvalue(), stderr.getvalue()

    def test_publishing_and_merging_follow_the_rule_of_the_other_surfaces(self):
        fresh, ctx = self.run_capture(FakeWordMenus())
        sentence = "Removes the selection and puts it on the clipboard. Available when something is selected."
        cut = "word.menus.text-selected.cut"
        old = [dict(r, behaviour=sentence) if r["id"] == cut else r for r in copy.deepcopy(fresh)]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "menus.json"
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx), merge=False)
            self.assertEqual(code, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), cu.render(fresh))
            out.write_text(cu.render(old), encoding="utf-8")
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(fresh), [], ctx))
            self.assertEqual(code, 0)
            written = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))}
            self.assertEqual(written[cut]["behaviour"], sentence)  # written by hand: carried
            before = out.read_bytes()
            # A capture that is not whole, and one that failed in the middle, publish nothing: the file stays
            # byte for byte what it was, with the menu closed and the capture's document closed unsaved.
            broken = [r for r in copy.deepcopy(fresh) if r["id"] != "word.menus.footer.translate"]
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("the menus capture is not whole", err)
            self.assertIn("word.menus.footer: holds 30 of the 31 records the capture recorded", err)
            word = FakeWordMenus(stranger="hyperlink")
            code, _, err = self.run_main(out, lambda *a: (self.run_capture(word)[0], [], None))
            self.assertEqual(code, 1)
            self.assertIn("the Hyperlink menu holds a Slider", err)
            self.assertEqual((word.open, word.sub, word.document), (False, None, False))
            self.assertEqual(out.read_bytes(), before)

    def test_commands_are_written_on_fresh_capture_and_updated_or_cleared_on_merge(self):
        wm = cu.word_menus
        fresh, ctx = self.run_capture(FakeWordMenus())
        by_id = {r["id"]: r for r in fresh}
        self.assertEqual(by_id["word.menus.text-selected.cut"]["idMso"], "Cut")
        self.assertEqual(by_id["word.menus.text-selected.link"]["idMso"], "InsertLinkGallery")
        self.assertEqual(by_id["word.menus.shape.bring-to-front"]["idMso"], "ObjectBringForwardMenu")
        self.assertNotIn("idMso", by_id["word.menus.shape.bring-to-front.bring-to-front"])
        self.assertEqual(by_id["word.menus.shape.mini-toolbar.style"]["idMso"], "ShapeStylesGallery")
        self.assertNotIn("idMso", by_id["word.menus.comment.delete-thread"])
        # Merge proof: update one COMMANDS entry to a different idMso and change another from an old stale idMso
        # back to its documented reason. Read back the published file and verify single ID survival, retained
        # hand-authored fields, updated idMso, and cleared stale idMso (plan review gap 4).
        copy_id = "word.menus.text-selected.copy"
        syn_id = "word.menus.text-selected.synonyms"
        copy_note = "Copies the selected word to the clipboard."
        syn_note = "Opens synonym suggestions for the selected word."
        old = copy.deepcopy(fresh)
        next(r for r in old if r["id"] == copy_id)["behaviour"] = copy_note
        old_syn = next(r for r in old if r["id"] == syn_id)
        old_syn["behaviour"] = syn_note
        old_syn["idMso"] = "Thesaurus"  # stale idMso from an earlier mapping
        updated_commands = dict(wm.COMMANDS)
        updated_commands[copy_id] = ("idMso", "CopyAsPicture")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "menus.json"
            out.write_text(cu.render(old), encoding="utf-8")
            with unittest.mock.patch.dict(wm.COMMANDS, updated_commands, clear=True):
                rebuilt, rctx = self.run_capture(FakeWordMenus())
                code, _, err = self.run_main(out, lambda *a: (copy.deepcopy(rebuilt), [], rctx), merge=True)
            self.assertEqual(code, 0, err)
            published = json.loads(out.read_text(encoding="utf-8"))
            copy_matches = [r for r in published if r["id"] == copy_id]
            syn_matches = [r for r in published if r["id"] == syn_id]
            self.assertEqual(len(copy_matches), 1)
            self.assertEqual(len(syn_matches), 1)
            self.assertEqual(copy_matches[0]["behaviour"], copy_note)
            self.assertEqual(copy_matches[0]["idMso"], "CopyAsPicture")
            self.assertEqual(syn_matches[0]["behaviour"], syn_note)
            self.assertNotIn("idMso", syn_matches[0])

    def test_menus_are_words_alone(self):
        args = type("A", (), {"app": "excel", "menus": True})()
        with self.assertRaises(cu.Refused) as ctx:
            cu.capture(args, None, None, None)
        self.assertIn("--menus captures Word's context menus and mini toolbars only", str(ctx.exception))

    def test_menus_capture_emits_verified_process_exit_observation(self):
        records, _ = self.run_capture(FakeWordMenus())

        class FakeProc:
            def __init__(self, pid, exited_result, code_result, raise_on_code=False):
                self.pid = pid
                self._exited = exited_result
                self._code = code_result
                self._raise_on_code = raise_on_code
                self.closed = False
                self.events = []

            def exited(self, seconds):
                self.events.append("exited")
                return self._exited

            def exit_code(self):
                assert not self.closed, "exit_code() must be read before close() releases the handle"
                self.events.append("exit_code")
                if self._raise_on_code:
                    raise OSError("GetExitCodeProcess failed")
                return self._code

            def close(self):
                self.events.append("close")
                self.closed = True

        def run_case(proc, timeout_in_close_impl=False):
            launched = object.__new__(cu.Launched)
            launched.key = "word"
            launched.exe = "WINWORD.EXE"
            launched.owned = True
            launched.proc = proc
            launched.created = []
            launched._created_meta = []
            launched.document_refs = None
            launched.app = type("A", (), {"Quit": lambda self: None})()
            launched.hwnd = 5
            launched._apartment = None
            launched._saved_clipboard = None
            launched.exit_observation = None
            launched._dialog_held = lambda: False
            launched._release_marshaled_app = lambda: None
            launched.open_documents = lambda: 0
            launched._protected_windows = lambda: 0
            if timeout_in_close_impl:
                launched._call_com = lambda fn, timeout=None: (_ for _ in ()).throw(TimeoutError("close timeout"))
            else:
                launched._call_com = lambda fn, timeout=None: fn()

            def fake_capture(args, lch, uia, win):
                return copy.deepcopy(records), [], cu.Context("word", BUILD, set(), origin=(0, 0))

            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "menus.json"
                real_capture = cu.capture
                cu.capture = fake_capture
                stdout, stderr = io.StringIO(), io.StringIO()
                try:
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = cu.main(
                            ["--app", "word", "--menus", "--out", str(out)],
                            launcher=lambda app: launched,
                            uia_factory=lambda: None,
                            win_factory=lambda: None,
                        )
                finally:
                    cu.capture = real_capture
                return code, stdout.getvalue(), stderr.getvalue()

        # 1. Normal exit with code 0 emits verified clean-exit observation before handle close.
        p_ok = FakeProc(4242, True, 0)
        code, out, err = run_case(p_ok)
        self.assertEqual(code, 0, err)
        self.assertEqual(p_ok.events, ["exited", "exit_code", "close"])
        self.assertIn("capture-owned WINWORD.EXE (pid 4242) exited cleanly (exit code 0)", out)
        self.assertIn("0 capture-owned WINWORD.EXE processes remain", out)

        # 2. Grace-period exit with code 0 emits verified clean-exit observation.
        p_grace = FakeProc(4343, True, 0)
        code, out, err = run_case(p_grace, timeout_in_close_impl=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(p_grace.events, ["exited", "exit_code", "close"])
        self.assertIn("capture-owned WINWORD.EXE (pid 4343) exited cleanly (exit code 0)", out)

        # 3. Nonzero exit code emits diagnostic and never claims a clean exit.
        p_nz = FakeProc(4444, True, 7)
        code, out, err = run_case(p_nz)
        self.assertEqual(code, 0, err)
        self.assertIn("capture-owned WINWORD.EXE (pid 4444) exited with non-zero exit code 7", out)
        self.assertNotIn("exited cleanly", out)

        # 4. Failed exit_code() query emits unavailable diagnostic and never claims a clean exit.
        p_err = FakeProc(4545, True, None, raise_on_code=True)
        code, out, err = run_case(p_err)
        self.assertEqual(code, 0, err)
        self.assertIn("capture-owned WINWORD.EXE (pid 4545) exited (exit code unavailable)", out)
        self.assertNotIn("exited cleanly", out)

        # 5. Still-running process returns exit 1 with stderr diagnostic, no traceback, and no clean-exit claim.
        p_stuck = FakeProc(4646, False, 0)
        code, out, err = run_case(p_stuck)
        self.assertEqual(code, 1)
        self.assertIn("did not exit", err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("exited cleanly", out)
        self.assertNotIn("exited cleanly", err)
        self.assertNotIn("exit_code", p_stuck.events)

        # 6. Concurrent COM worker + grace-period timeout: handle is queried and closed exactly once,
        # and verified exit code 0 is retained without being overwritten.
        import threading
        worker_entered = threading.Event()
        release_worker = threading.Event()

        class RacingProc(FakeProc):
            def exited(self, seconds):
                self.events.append("exited")
                worker_entered.set()
                release_worker.wait(timeout=5.0)
                return self._exited

        p_race = RacingProc(4747, True, 0)
        launched_race = object.__new__(cu.Launched)
        launched_race.key = "word"
        launched_race.exe = "WINWORD.EXE"
        launched_race.owned = True
        launched_race.proc = p_race
        launched_race.created = []
        launched_race._created_meta = []
        launched_race.document_refs = None
        launched_race.app = type("A", (), {"Quit": lambda self: None})()
        launched_race.hwnd = 5
        launched_race._apartment = None
        launched_race._saved_clipboard = None
        launched_race.exit_observation = None
        launched_race._proc_lock = threading.Lock()
        launched_race._proc_gone = None
        launched_race._dialog_held = lambda: False
        launched_race._release_marshaled_app = lambda: None
        launched_race.open_documents = lambda: 0
        launched_race._protected_windows = lambda: 0
        worker_thread = []

        def racing_call_com(fn, timeout=None):
            t = threading.Thread(target=fn, daemon=True)
            worker_thread.append(t)
            t.start()
            assert worker_entered.wait(timeout=5.0)
            release_worker.set()
            raise TimeoutError("COM close timed out while worker was finishing")

        launched_race._call_com = racing_call_com
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "menus.json"
            real_capture = cu.capture
            cu.capture = lambda args, lch, uia, win: (copy.deepcopy(records), [], cu.Context("word", BUILD, set(), origin=(0, 0)))
            stdout, stderr = io.StringIO(), io.StringIO()
            try:
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = cu.main(
                        ["--app", "word", "--menus", "--out", str(out)],
                        launcher=lambda app: launched_race,
                        uia_factory=lambda: None,
                        win_factory=lambda: None,
                    )
            finally:
                cu.capture = real_capture
                for t in worker_thread:
                    t.join(timeout=5.0)
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(p_race.events.count("close"), 1)
        self.assertEqual(p_race.events, ["exited", "exit_code", "close"])
        self.assertIn("capture-owned WINWORD.EXE (pid 4747) exited cleanly (exit code 0)", stdout.getvalue())

        # 7. Failure path (Gone during capture): emits cleanup exit observation on stderr and preserves exit 1.
        p_gone = FakeProc(4848, True, 7)
        launched_gone = object.__new__(cu.Launched)
        launched_gone.key = "word"
        launched_gone.exe = "WINWORD.EXE"
        launched_gone.owned = True
        launched_gone.proc = p_gone
        launched_gone.created = []
        launched_gone._created_meta = []
        launched_gone.document_refs = None
        launched_gone.app = type("A", (), {"Quit": lambda self: None})()
        launched_gone.hwnd = 5
        launched_gone._apartment = None
        launched_gone._saved_clipboard = None
        launched_gone.exit_observation = None
        launched_gone._proc_lock = threading.Lock()
        launched_gone._proc_gone = None
        launched_gone._dialog_held = lambda: False
        launched_gone._release_marshaled_app = lambda: None
        launched_gone.open_documents = lambda: 0
        launched_gone._protected_windows = lambda: 0
        launched_gone._call_com = lambda fn, timeout=None: fn()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "menus.json"
            real_capture = cu.capture
            cu.capture = lambda args, lch, uia, win: (_ for _ in ()).throw(cu.Gone("Word vanished"))
            stdout, stderr = io.StringIO(), io.StringIO()
            try:
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = cu.main(
                        ["--app", "word", "--menus", "--out", str(out)],
                        launcher=lambda app: launched_gone,
                        uia_factory=lambda: None,
                        win_factory=lambda: None,
                    )
            finally:
                cu.capture = real_capture
        self.assertEqual(code, 1)
        self.assertIn("an element vanished while it was read: Word vanished", stderr.getvalue())
        self.assertIn("capture-owned WINWORD.EXE (pid 4848) exited with non-zero exit code 7", stderr.getvalue())
        self.assertNotIn("exited cleanly", stderr.getvalue())


class WordMenusOwner(unittest.TestCase):
    """What the process that owns Word does for the menus capture (D02 T01 §35): the document is the capture's own
    new blank one before anything is written to it, and a selection is one a listed context names."""

    class Doc:
        closed = False

        def __init__(self, path="", end=1):
            self.Path, self.Name, self.FullName, self.writes = path, "Document2", "Document2", []
            outer = self

            class Content:
                End = end

                def __getattr__(self, name):
                    outer.writes.append(name)
                    raise AssertionError(f"the document was written to ({name})")
            self.Content = Content()

        def __getattr__(self, name):
            self.writes.append(name)
            raise AssertionError(f"the document was touched ({name})")

    def owner(self, doc):
        launched = cu.Launched.__new__(cu.Launched)
        launched.key, launched.hwnd, launched.created = "word", 5, []
        launched._check_alone_impl = lambda: None
        launched.app = type("App", (), {"Documents": type("Docs", (), {"Add": lambda self: doc})()})()
        return launched

    def test_a_document_that_is_not_the_captures_own_blank_one_is_refused_before_any_write(self):
        for doc in (self.Doc(path="C:\\Users\\someone\\Report.docx"), self.Doc(end=412)):
            launched = self.owner(doc)
            with self.assertRaises(cu.Refused) as ctx:
                launched._word_action_impl("menus_document")
            self.assertIn("is not a new blank one; nothing was written to it and it is left as it is",
                          str(ctx.exception))
            self.assertEqual(doc.writes, [])
            self.assertIsNone(getattr(launched, "_fixture_doc", None))  # it is not taken as the capture's to close

    def test_a_second_document_is_never_started_over_one_still_open(self):
        launched = self.owner(self.Doc())
        launched._fixture_doc = object()
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("menus_document")
        self.assertIn("another document of the capture's is still open", str(ctx.exception))

    def test_only_a_listed_selection_is_made_and_only_in_the_captures_document(self):
        launched = self.owner(self.Doc())
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("menus_target", kind="text-selected")
        self.assertIn("the capture's own document for the menus is not open", str(ctx.exception))
        launched._fixture_doc = self.Doc()
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("menus_target", kind="everything")
        self.assertIn("menus_target selects what a listed context names only, not 'everything'", str(ctx.exception))
        self.assertEqual(launched._fixture_doc.writes, [])

    def test_a_right_click_needs_the_documents_own_window(self):
        win = cu.Win.__new__(cu.Win)
        posted = []
        win.user32 = type("U", (), {"IsWindow": lambda self, h: h == 77,
                                    "ScreenToClient": lambda self, h, p: None,
                                    "PostMessageW": lambda self, *a: posted.append(a)})()
        win.wt = type("WT", (), {"POINT": lambda self, x, y: type("P", (), {"x": x - 100, "y": y - 50})()})()
        win.ct = type("CT", (), {"byref": lambda self, p: p})()
        for hwnd in (0, None, True, 78, "77"):
            with self.assertRaises(cu.Refused):
                win.right_click(hwnd, 300, 400)
        self.assertEqual(posted, [])
        win.right_click(77, 300, 400)
        where = (350 << 16) | 200
        self.assertEqual(posted, [(77, 0x0204, 0x0002, where), (77, 0x0205, 0, where)])

    def test_a_menu_a_stopped_capture_left_open_is_closed_by_the_process_that_owns_word(self):
        # The capture runs in a worker that a time limit or Ctrl+C ends; the menu it left open is closed from the
        # process that outlives it, before Word is asked to close anything else.
        class Win:
            def __init__(self, closes=True):
                self.open, self.sent, self.closes = [88, 89], [], closes

            def windows_of(self, pid, class_name=None):
                if class_name is not None:
                    return [91] if class_name == "NUIDialog" else []
                return [5, 91] + self.open

            def dismiss_surface(self, hwnd, element=None):
                self.sent.append(hwnd)
                if self.closes:
                    self.open = []
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            for known, closes, sent in (({5}, True, [88, 89, 5]), ({5}, False, [88, 89, 5] * 3), (None, True, []),
                                        ({5, 88, 89}, True, [])):
                launched, win = self.owner(self.Doc()), Win(closes)
                launched.proc = type("P", (), {"pid": 9})()
                launched._get_win = lambda win=win: win
                launched._menus_known = known
                launched._dismiss_left_menus()
                self.assertEqual(win.sent, sent, (known, closes))  # never the Layout Options window (91)
                self.assertIsNone(launched._menus_known)
        finally:
            cu.time.sleep = real_sleep

    def test_an_element_that_went_away_while_it_was_walked_is_gone_not_a_crash(self):
        # A menu Word is still building, or has just closed, answers a walk of its elements with a COM error: the
        # wrapper says Gone, as it does for an element that went away while it was read, and nothing else is hidden.
        class Raw:
            CurrentAutomationId = CurrentAccessKey = CurrentClassName = CurrentName = ""
            CurrentControlType, CurrentIsOffscreen, CurrentIsEnabled = "MenuItem", False, True
            CurrentBoundingRectangle = type("R", (), {"left": 0, "top": 0, "right": 10, "bottom": 10})()

        def walker(first, following):
            def step(answer):
                def ask(self, raw):
                    if isinstance(answer, Exception):
                        raise answer
                    return answer
                return ask
            return type("Walker", (), {"GetFirstChildElement": step(first), "GetNextSiblingElement": step(following)})()

        def element(first, following):
            uia = type("Uia", (), {"walker": walker(first, following), "type_name": lambda self, role: role})()
            return cu.Element(uia, Raw())
        for walk in ("children", "quiet_children"):
            self.assertEqual(len(list(getattr(element(Raw(), None), walk)())), 1)
            with self.assertRaises(cu.Gone):
                list(getattr(element(COMError("element not available"), None), walk)())
            with self.assertRaises(cu.Gone):  # the first child was there, the next was not
                list(getattr(element(Raw(), COMError("element not available")), walk)())
            with self.assertRaises(ZeroDivisionError):  # any other failure is not an element that went away
                list(getattr(element(ZeroDivisionError("a fault of the tool's own"), None), walk)())


class StateDoc:
    """A fixture document as the fake Word opens it (D02 T01 §36): what Word says of it, and how it was closed."""

    def __init__(self, word, path, says):
        self.word, self.path, self.says, self.closed, self.Name, self.FullName = word, path, says, None, "f", path

    def __getattr__(self, name):
        says = self.__dict__.get("says", {})
        if name in says:
            return says[name]
        raise AttributeError(name)

    def Close(self, SaveChanges=None):
        self.closed = SaveChanges
        self.word.documents.remove(self)


class FakeStateWord:
    """The Word the capture owns, with its one blank document, for the owner side of --state: it closes its
    untouched blank document when a file is opened beside it, as Word does, and logs every call."""

    def __init__(self, says=None, among_documents=False, windows_before=0, new_windows=(88,), keeps_blank=False):
        self.says, self.calls, self.among, self.keeps_blank = says, [], among_documents, keeps_blank
        self.blank = type("Blank", (), {"Name": "Document1", "FullName": "Document1", "closed": False})()
        self.documents, self.protected, self.new_windows, self.shown = [self.blank], windows_before, new_windows, []
        word = self

        class Documents:
            @property
            def Count(self):
                return len(word.documents)

            def Open(self, path, AddToRecentFiles=True, ConfirmConversions=True):
                word.calls.append(("Open", path, AddToRecentFiles))
                word.close_blank()
                doc = StateDoc(word, path, word.says or {})
                word.documents.append(doc)
                return doc

        class Windows:
            @property
            def Count(self):
                return word.protected

            def Open(self, path, AddToRecentFiles=True):
                word.calls.append(("ProtectedOpen", path, AddToRecentFiles))
                word.close_blank()
                word.protected += 1
                word.shown = list(word.new_windows)
                if word.among:
                    word.documents.append(StateDoc(word, path, {}))

                class Window:
                    def Close(self):
                        word.calls.append(("CloseWindow", path))
                        word.protected -= 1
                        word.shown = []
                return Window()
        self.Documents, self.ProtectedViewWindows = Documents(), Windows()

    def close_blank(self):
        if not self.keeps_blank and self.blank in self.documents:
            self.documents.remove(self.blank)
            self.blank.closed = True

    def windows_of(self, pid, class_name=None):
        return [5] + self.shown

    def top(self, hwnd):
        return hwnd


class WordStateOwner(unittest.TestCase):
    """What the process that owns Word does for --state (D02 T01 §36): a fixture of the list is opened as its state
    needs, Word confirms the state, the file's digest is kept, and everything it opened is closed unsaved."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = holder.name
        patcher = unittest.mock.patch.dict(os.environ, {"OFFICE_SCRATCH": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.home = cu.word_states.folder()
        self.home.mkdir(parents=True)
        for state in cu.word_states.STATES:
            (self.home / state["file"]).write_bytes(b"a fixture of " + state["name"].encode())

    def owner(self, word):
        launched = cu.Launched.__new__(cu.Launched)
        launched.key, launched.exe, launched.hwnd, launched.created = "word", "WINWORD.EXE", 5, [word.blank]
        launched._created_meta = [{"name": "Document1", "full_name": "Document1"}]
        launched.app, launched.proc = word, type("P", (), {"pid": 9})()
        launched._check_alone_impl = lambda: None
        launched._restore_saved_clipboard = lambda: None
        launched._get_win = lambda: word
        launched.window_handle = lambda: 55
        return launched

    def refused(self, launched, *said, **kwargs):
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("open_state", **kwargs)
        for text in said:
            self.assertIn(text, str(ctx.exception))
        return str(ctx.exception)

    def test_a_fixture_is_opened_in_its_state_and_closed_unsaved(self):
        word = FakeStateWord({"ReadOnly": True, "ReadOnlyRecommended": False})
        launched = self.owner(word)
        path = (self.home / "read-only.docx").resolve()
        got = launched._word_action_impl("open_state", state="read-only")
        self.assertEqual(got, {"hwnd": 55, "state": "read-only"})
        self.assertEqual(word.calls, [("Open", str(path), False)])  # nothing is added to the recent files
        self.assertEqual((launched._fixture_path, launched._fixture_sha256),
                         (path, hashlib.sha256(path.read_bytes()).hexdigest()))
        # Word closed its own blank document when the file opened: it is no longer the capture's to check or close
        self.assertEqual((launched.created, launched._created_meta), ([], []))
        doc = launched._fixture_doc
        launched._word_action_impl("close_fixture")
        self.assertEqual((doc.closed, launched._fixture_doc, word.documents), (0, None, []))
        # a Word that keeps its blank document keeps it the capture's
        word = FakeStateWord({"ReadOnly": True, "ReadOnlyRecommended": False}, keeps_blank=True)
        launched = self.owner(word)
        launched._word_action_impl("open_state", state="read-only")
        self.assertEqual(launched.created, [word.blank])

    def test_a_fixture_word_does_not_confirm_is_closed_and_refused(self):
        word = FakeStateWord({"ReadOnly": False, "ReadOnlyRecommended": False})
        launched = self.owner(word)
        self.refused(launched, "the fixture read-only.docx did not open in the read-only state (ReadOnly is False, "
                     "not True); make the fixtures again with python scripts/make-word-state-fixtures.py",
                     state="read-only")
        self.assertEqual((word.documents, launched._fixture_doc), ([], None))  # closed again, unsaved
        word = FakeStateWord({"ReadOnly": True})  # Word will not say whether it is final: never taken as final
        self.refused(self.owner(word), "Final could not be read (AttributeError)", state="final")

    def test_only_a_fixture_of_the_list_in_the_fixtures_folder_is_opened(self):
        word = FakeStateWord({"ReadOnly": False})
        launched = self.owner(word)
        stray = Path(self.tmp) / "saved.docx"
        stray.write_bytes(b"not a fixture")
        (self.home / "report.docx").write_bytes(b"someone's report")
        for path in (stray, self.home / ".." / ".." / "saved.docx", self.home / "report.docx"):
            self.refused(launched, "is not a fixture of scripts/lib/word_states.py", state="saved", path=str(path))
        self.refused(launched, "final.docx is not the fixture of the saved state", state="saved",
                     path=str(self.home / "final.docx"))
        self.refused(launched, "'unknown' is not a document state", state="unknown")
        self.refused(launched, "None is not a document state")
        (self.home / "saved.docx").unlink()
        self.refused(launched, "does not exist; make it with python scripts/make-word-state-fixtures.py",
                     state="saved")
        self.assertEqual(word.calls, [])  # nothing was opened for any of them
        launched._fixture_doc = object()
        self.refused(launched, "another document of the capture's is still open", state="final")

    def test_protected_view_is_a_window_of_its_own_and_not_a_document(self):
        word = FakeStateWord()
        launched = self.owner(word)
        path = (self.home / "protected-view.docx").resolve()
        got = launched._word_action_impl("open_state", state="protected-view")
        self.assertEqual(got, {"hwnd": 88, "state": "protected-view"})
        self.assertEqual(word.calls, [("ProtectedOpen", str(path), False)])
        self.assertEqual((launched.created, word.documents, word.protected), ([], [], 1))
        with self.assertRaises(cu.Refused) as ctx:  # Word gives no document to ask in Protected View
            launched._word_action_impl("document_state")
        self.assertIn("shown in Protected View", str(ctx.exception))
        launched._word_action_impl("close_fixture")
        self.assertEqual((word.calls[-1], word.protected, launched._state_window), (("CloseWindow", str(path)), 0, None))
        # it opened among the documents, or more than one window shows it: closed again and refused
        for word, said in ((FakeStateWord(among_documents=True), "it opened among the documents, not in Protected "
                                                                  "View"),
                           (FakeStateWord(new_windows=(88, 89)), "2 new Word windows show it, not one"),
                           (FakeStateWord(new_windows=()), "0 new Word windows show it, not one")):
            launched = self.owner(word)
            real_wait, cu.wait_for = cu.wait_for, lambda test, seconds=0, step=0: test()
            try:
                self.refused(launched, "did not open in the protected-view state", said, state="protected-view")
            finally:
                cu.wait_for = real_wait
            self.assertEqual((word.protected, launched._state_window), (0, None))

    def test_a_fixture_that_changed_while_it_was_open_refuses_the_run(self):
        word = FakeStateWord({"ReadOnly": False, "ReadOnlyRecommended": False, "Final": False,
                              "CompatibilityMode": 15, "RemovePersonalInformation": False})
        launched = self.owner(word)
        launched._word_action_impl("open_state", state="saved")
        (self.home / "saved.docx").write_bytes(b"saved over by something")
        with self.assertRaises(cu.Refused) as ctx:
            launched._word_action_impl("close_fixture")
        self.assertIn("was modified during capture", str(ctx.exception))
        self.assertEqual(word.documents, [])  # it was still closed, unsaved

    def test_a_protected_view_window_that_is_not_the_captures_stops_everything(self):
        word = FakeStateWord()
        word.documents = []
        launched = self.owner(word)
        launched.created, launched._created_meta = [], []
        del launched._check_alone_impl  # the real check
        launched.open_documents = lambda: len(word.documents)
        launched._check_alone_impl()  # no document, no window: nothing of anyone's
        word.protected = 1
        with self.assertRaises(cu.Refused) as ctx:
            launched._check_alone_impl()
        self.assertIn("shows 1 Protected View window(s) and the capture opened 0", str(ctx.exception))
        launched._state_window = object()
        launched._check_alone_impl()  # the one window is the capture's own
        word.protected = 2
        with self.assertRaises(cu.Refused) as ctx:
            launched._check_alone_impl()
        self.assertIn("shows 2 Protected View window(s) and the capture opened 1", str(ctx.exception))
        other = cu.Launched.__new__(cu.Launched)
        other.key, other.app = "excel", object()
        self.assertEqual(other._protected_windows(), 0)  # an app that has none

    def test_signed_fixture_refuses_unsigned_or_tampered_before_capture(self):
        # D02 T01 §47: open_state refuses an unsigned or tampered signed.docx and closes it unsaved
        word = FakeStateWord({"ReadOnly": True})
        launched = self.owner(word)
        with unittest.mock.patch.object(cu.word_states, "verify_ooxml_signature", return_value=[]):
            self.refused(launched, "did not open in the signed state", "Signatures could not be read", state="signed")
        self.assertEqual((word.documents, launched._fixture_doc), ([], None))
        sig_item = type("Sig", (), {"IsSigned": True, "Signer": cu.word_states.SIGNER_CN})()
        sigs = type("Sigs", (), {"Count": 1, "Item": lambda self, i: sig_item})()
        word = FakeStateWord({"ReadOnly": True, "Signatures": sigs})
        launched = self.owner(word)
        with unittest.mock.patch.object(cu.word_states, "verify_ooxml_signature",
                                        return_value=["OOXML package signature is not intact (ERR:verify=InvalidSignature)"]):
            self.refused(launched, "did not open in the signed state", "InvalidSignature", state="signed")
        self.assertEqual((word.documents, launched._fixture_doc), ([], None))
        # Valid COM + valid cryptographic OOXML signature succeeds
        word = FakeStateWord({"ReadOnly": True, "Signatures": sigs})
        launched = self.owner(word)
        with unittest.mock.patch.object(cu.word_states, "verify_ooxml_signature", return_value=[]):
            got = launched._word_action_impl("open_state", state="signed")
        self.assertEqual(got, {"hwnd": 55, "state": "signed"})
        launched._word_action_impl("close_fixture")
        self.assertEqual((word.documents, launched._fixture_doc), ([], None))


class WordStates(unittest.TestCase):
    """--backstage --state over a fake (D02 T01 §36): the fixture opened first and closed on every path, the
    capture turned into the state's records, and what is published."""

    def launched(self, log, fail_close=False):
        def action(self, name, **kw):
            log.append((name, kw.get("state")))
            if name == "close_fixture" and fail_close:
                raise cu.Refused("Word contextual fixture saved.docx was modified during capture")
            return {"hwnd": 5}
        return type("L", (), {"hwnd": 5, "word_action": action})()

    def run_state(self, captured, state="saved", fail_close=False, raises=None, log=None, **args):
        log = [] if log is None else log
        args = type("A", (), dict({"app": "word", "backstage": True, "state": state}, **args))()

        def inner(a, launched, uia, win):
            log.append(("capture", None))
            if raises is not None:
                raise raises
            return captured, [], cu.Context("word", BUILD, set())
        real, cu._capture = cu._capture, inner
        try:
            return cu.capture(args, self.launched(log, fail_close), None, None), log
        finally:
            cu._capture = real

    def blank(self):
        return json.loads((cu.INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))

    def test_the_fixture_is_opened_before_the_capture_and_closed_after_it_on_every_path(self):
        facts = [{k: v for k, v in r.items() if k not in cu.word_states.HAND} for r in self.blank()]
        (records, problems, _), log = self.run_state(facts)
        self.assertEqual(log, [("open_state", "saved"), ("capture", None), ("close_fixture", None)])
        cu.word_states_check(records)
        root = records[0]
        self.assertEqual((root["id"], root["captureState"], root["itemCount"]),
                         ("word.backstage.states.saved", "saved", len(records) - 1))
        # the blank capture's own facts over a fixture: every page is unchanged, every entry has its counterpart
        self.assertTrue(all(r.get("unchanged") or r["kind"] == "control" for r in records[1:]))
        self.assertTrue(all("variantOf" in r for r in records[1:]))
        # a capture that fails still closes the fixture, and a fixture that changed refuses what was captured
        for failure in (cu.Refused("the Backstage page 'Info' did not load"), cu.Gone("an element went away"),
                        KeyboardInterrupt()):
            log = []
            with self.assertRaises(type(failure)):
                self.run_state(facts, raises=failure, log=log)
            self.assertEqual(log, [("open_state", "saved"), ("capture", None), ("close_fixture", None)])
        with self.assertRaises(cu.Refused) as ctx:
            self.run_state(facts, fail_close=True)
        self.assertIn("was modified during capture", str(ctx.exception))
        # a fixture that cannot be opened is never captured over, and nothing is closed that was not opened
        log = []

        def refuses(self, name, **kw):
            log.append((name, kw.get("state")))
            raise cu.Refused("the fixture saved.docx does not exist")
        args = type("A", (), {"app": "word", "backstage": True, "state": "saved"})()
        with self.assertRaises(cu.Refused):
            cu.capture(args, type("L", (), {"hwnd": 5, "word_action": refuses})(), None, None)
        self.assertEqual(log, [("open_state", "saved")])

    def test_a_state_is_asked_for_with_backstage_alone_and_from_the_list(self):
        for args, said in (({"backstage": False}, "--state is given with --app word --backstage"),
                           ({"app": "excel"}, "--state is given with --app word --backstage")):
            with self.assertRaises(cu.Refused) as ctx:
                self.run_state([], **args)
            self.assertIn(said, str(ctx.exception))
        with self.assertRaises(cu.Refused) as ctx:
            self.run_state([], state="unknown")
        self.assertIn("'unknown' is not a document state", str(ctx.exception))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as err:
            cu.main(["--app", "word", "--options", "--state", "saved"], launcher=_never_start)
        self.assertIn("--state is given with --app word --backstage", err.getvalue())
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cu.main(["--app", "word", "--backstage", "--state", "unknown"], launcher=_never_start)

    def test_signed_state_refuses_unsigned_or_tampered_before_merge_modifies_file(self):
        # D02 T01 §47: entry-point refusal leaves prior backstage-states.json byte-for-byte intact
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage-states.json"
            prior = b'[{"id": "prior"}]\n'
            out.write_bytes(prior)
            launched = type("L", (), {
                "hwnd": 5, "close": lambda self: None,
                "word_action": lambda self, name, **kw: (_ for _ in ()).throw(
                    cu.Refused("the fixture signed.docx did not open in the signed state (OOXML package signature is not intact)")
                ),
            })()
            stdout, stderr = io.StringIO(), io.StringIO()
            with unittest.mock.patch.object(cu, "installed_build", return_value=BUILD), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--backstage", "--state", "signed", "--merge", "--out", str(out)],
                               launcher=lambda *_a, **_kw: launched, uia_factory=lambda: None)
            self.assertEqual(code, 1)
            self.assertIn("did not open in the signed state", stderr.getvalue())
            self.assertEqual(out.read_bytes(), prior)

    def test_a_capture_the_state_cannot_hold_publishes_nothing(self):
        stranger = [{"id": "word.options.general", "app": "word", "kind": "group", "label": "General", "order": 0}]
        with self.assertRaises(cu.Refused) as ctx:
            self.run_state(stranger)
        self.assertIn("which is not a Backstage record; nothing is published", str(ctx.exception))

    def run_main(self, out, capture, state="saved", merge=True):
        launched = type("L", (), {"hwnd": 5, "close": lambda self: None})()
        real, cu.capture = cu.capture, capture
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cu.main(["--app", "word", "--backstage", "--state", state, "--out", str(out)]
                               + (["--merge"] if merge else []),
                               launcher=lambda app: launched, uia_factory=lambda: None, win_factory=lambda: None)
        finally:
            cu.capture = real
        return code, stdout.getvalue(), stderr.getvalue()

    def state_capture(self, state, extra=()):
        facts = [{k: v for k, v in r.items() if k not in cu.word_states.HAND} for r in self.blank()] + list(extra)
        return cu.word_states.state_records(cu.word_states.by_name(state), facts, self.blank())

    def test_a_state_is_published_into_its_own_file_and_replaces_only_itself(self):
        ctx = cu.Context("word", BUILD, set())
        saved, final = self.state_capture("saved"), self.state_capture("final")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "backstage-states.json"
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(saved), [], ctx), merge=False)
            self.assertEqual(code, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), cu.render(saved))
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(final), [], ctx), state="final")
            self.assertEqual(code, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), cu.render(saved + final))
            # a hand-written field on a record of one state is carried by that state's recapture alone
            told = [dict(r, behaviour="Closes the document. Always available.")
                    if r["id"] == "word.backstage.states.saved.close" else r for r in saved + final]
            out.write_text(cu.render(told), encoding="utf-8")
            code, _, _ = self.run_main(out, lambda *a: (copy.deepcopy(saved), [], ctx))
            self.assertEqual(code, 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            by_id = {r["id"]: r for r in written}
            self.assertEqual(by_id["word.backstage.states.saved.close"]["behaviour"],
                             "Closes the document. Always available.")
            self.assertEqual([r for r in written if r["captureState"] == "final"], final)
            # round 1, finding 2: an unchanged page is bound to the blank page it equalled. After the blank capture
            # was made again every state is stale; each is captured again in turn, and the file takes the fresh
            # one while another is still stale, which the checker goes on refusing.
            stale = [dict(r, blankDigest="0" * 64) if r.get("unchanged") and r["captureState"] == "final"
                     else r for r in written]
            out.write_text(cu.render(stale), encoding="utf-8")
            code, _, err = self.run_main(out, lambda *a: (copy.deepcopy(saved), [], ctx))
            self.assertEqual((code, err), (0, ""))
            merged = json.loads(out.read_text(encoding="utf-8"))
            with self.assertRaises(cu.Refused) as refused:
                cu.word_states_check(merged)
            self.assertIn("word.backstage.states.final.home: the blank-document page it was captured as equal to "
                          "(word.backstage.home) is not what it was then", str(refused.exception))
            self.assertIn("is captured again (--backstage --state <name> --merge)", str(refused.exception))
            self.assertNotIn("word.backstage.states.saved.", str(refused.exception))
            # the state being captured is itself held to it: a capture that names another digest is not published
            out.write_text(cu.render(written), encoding="utf-8")
            wrong = [dict(r, blankDigest="1" * 64) if r.get("unchanged") else r for r in saved]
            code, _, err = self.run_main(out, lambda *a: (wrong, [], ctx))
            self.assertEqual(code, 1)
            self.assertIn("is not what it was then", err)
            self.assertEqual(out.read_text(encoding="utf-8"), cu.render(written))
            before = out.read_bytes()
            # a state capture that is not lawful, and a merge that is not, publish nothing
            broken = [dict(r, variantOf="word.backstage.gone") if r["id"].endswith(".close") else r for r in final]
            code, _, err = self.run_main(out, lambda *a: (broken, [], ctx), state="final")
            self.assertEqual(code, 1)
            self.assertIn("the state capture is not whole", err)
            self.assertIn("is not a record of the blank-document capture", err)
            code, _, err = self.run_main(out, lambda *a: (_ for _ in ()).throw(cu.Refused("the fixture saved.docx "
                                                                                           "did not open")))
            self.assertEqual(code, 1)
            self.assertEqual(out.read_bytes(), before)

    def window_capture(self, state, lower_shown):
        """Run the real capture over a fake window, with the fixture's opening and Backstage itself stood in for."""
        import argparse
        tab, lower = home()
        lower.rect = (0, 80, 1920, 200)
        root = E("Window", "final.docx - Word", kids=[E("Tab", "Ribbon Tabs", kids=[tab])]
                 + ([lower] if lower_shown else []))
        args = argparse.Namespace(app="word", backstage=True, state=state, layout="classic", merge=False, out=None)
        launched = type("L", (), {"hwnd": 5, "proc": type("P", (), {"pid": 7})(),
                                  "app": type("A", (), {"Build": "16.0.20625", "Version": "16.0"})(),
                                  "language": lambda self: 1033, "check_alone": lambda self: None,
                                  "word_action": lambda self, name, **kw: {"hwnd": 5}})()
        win = type("W", (), {"monitors": lambda self: [Profile.MONITOR], "place": lambda self, h, m: None,
                             "state": lambda self, h: dict(Profile.GOOD, origin=(0, 0), monitor=1)})()
        uia = type("U", (), {"element": lambda self, h: root})()
        saved = cu.installed_build, cu.time.sleep, cu.capture_word_backstage
        cu.installed_build, cu.time.sleep = lambda: BUILD, lambda s: None
        cu.capture_word_backstage = lambda *a, **kw: []
        try:
            return cu.capture(args, launched, uia, win)
        finally:
            cu.installed_build, cu.time.sleep, cu.capture_word_backstage = saved

    def test_a_document_whose_ribbon_word_collapses_is_not_held_to_the_rule_that_it_is_shown(self):
        # over a final document Word collapses the ribbon: the capture goes on, and bounds are still recorded
        records, problems, _ = self.window_capture("final", lower_shown=False)
        self.assertEqual((problems, records[0]["id"]), ([], "word.backstage.states.final"))
        # a fixture of such a state over which the ribbon is shown is not shown as its state is
        with self.assertRaises(cu.Refused) as ctx:
            self.window_capture("final", lower_shown=True)
        self.assertIn("the ribbon is shown over the final fixture, and scripts/lib/word_states.py says Word collapses "
                      "it over a document in that state", str(ctx.exception))
        # every other state is held to the rule: a window without its ribbon is refused
        with self.assertRaises(cu.Refused) as ctx:
            self.window_capture("saved", lower_shown=False)
        self.assertIn("the ribbon was not found in the app's window", str(ctx.exception))
        self.assertEqual(self.window_capture("saved", lower_shown=True)[1], [])
        self.assertEqual(cu.profile_problems(Profile.GOOD, Profile.MONITOR, 1033, None), [])
        self.assertEqual(cu.profile_problems(Profile.GOOD, Profile.MONITOR, 1033, 20), ["the ribbon is not always "
                                                                                       "shown"])
        self.assertEqual({s["name"] for s in cu.word_states.STATES if s.get("ribbon") == "collapsed"},
                         {"final", "protected-view", "signed"})


class BackstageStateFacts(unittest.TestCase):
    """What a document's state brings into Backstage, in the rules the blank-document capture also uses
    (D02 T01 §36): the document's own folder, and what is unavailable."""

    def test_the_documents_folder_is_recorded_by_what_it_is_and_never_by_its_path(self):
        wb = cu.word_backstage
        path = "C: » Users » someone » Documents » Reports"

        def base(rid, kind, label, order, node, parent, **extra):
            return {"id": rid, "kind": kind, "label": label, "order": order, "parent": parent, **extra}
        info = {"children": [
            {"role": "Group", "name": "Location Information", "class_name": "NetUISlabContainer", "children": [
                {"role": "Text", "name": "Location"},
                {"role": "Button", "name": path, "class_name": "NetUISimpleButton"}]},
            {"role": "Group", "name": "Location Information", "class_name": "NetUISlabContainer", "children": [
                {"role": "Button", "name": "Copy path", "class_name": "NetUIButton"}]},
            {"role": "Group", "name": "Share", "automation_id": "GroupShare", "children": [
                {"role": "Button", "name": path, "class_name": "NetUISimpleButton"},
                {"role": "Pane", "name": "", "children": [
                    {"role": "TabItem", "name": "Email", "class_name": "NetUISimpleButton"},
                    {"role": "Button", "name": "Browse", "class_name": "NetUISimpleButton"}]}]},
            {"role": "Group", "name": "Properties", "children": [
                {"role": "Button", "name": "Open File Location", "class_name": "NetUISimpleButton"}]}]}
        records = wb.record_tree("word.backstage.info", info, base)
        labels = [(r["id"][len("word.backstage.info."):], r["label"]) for r in records]
        self.assertEqual(labels, [
            ("location-information", "Location Information"), ("location-information.location", "Location"),
            ("location-information-2", "Location Information"), ("location-information-2.copy-path", "Copy path"),
            ("share", "Share"), ("share.location", "Location"), ("share.email", "Email"), ("share.browse", "Browse"),
            ("properties", "Properties"), ("properties.open-file-location", "Open File Location")])
        self.assertFalse(any("»" in json.dumps(r, ensure_ascii=False) or "someone" in json.dumps(r) for r in records))
        # the folder is no task of Share: it is never selected for a panel, though it stands in the task group
        share = [dict(r, idMso="GroupShare") if r["id"].endswith(".share") else r for r in records]
        pressed, ctx = [], cu.Context("word", BUILD, set())
        folder = E("Button", path)
        folder.activate = lambda: pressed.append("the folder")
        folder.is_selected = lambda: False
        email = E("TabItem", "Email")
        email.activate = lambda: pressed.append("Email")
        email.is_selected = lambda: True  # the task already selected shows its panel as the page's own
        ctx.elements = {"word.backstage.info.share.location": folder, "word.backstage.info.share.email": email}
        tasks = [r for r in share if r["id"] in ctx.elements or r["id"].endswith(".share")]
        self.assertEqual(cu.backstage_task_details(None, 5, "Share", tasks, ctx, set(), base, None, 0.3), [])
        self.assertEqual(pressed, [])

    def test_what_a_state_makes_unavailable_is_recorded_so_and_a_page_it_does_not_offer_is_never_opened(self):
        off = E("Button", "Print")
        off.is_enabled = False
        word = FakeWordBackstage({"Info": [E("Group", "Protect Document", kids=[E("Button", "Protect")])],
                                  "Print": [E("Group", "Print", kids=[off, E("Spinner", "Copies")])],
                                  "Share": [E("Group", "Share", kids=[E("Button", "Email")])]})
        for entry in word.nav.kids:
            if entry.name in ("Share", "Close"):
                entry.is_enabled = False
        uia = type("U", (), {"element": lambda self, h: word.root})()
        win = type("W", (), {"dismiss_surface": lambda self, hwnd, element: word.close()})()
        launched = type("L", (), {"hwnd": 5, "check_alone": lambda self: None})()
        real_sleep, cu.time.sleep = cu.time.sleep, lambda s: None
        try:
            records = cu.capture_word_backstage(launched, uia, win, cu.Context("word", BUILD, set()), set(), ready=0.3)
        finally:
            cu.time.sleep = real_sleep
        by_id = {r["id"]: r for r in records}
        self.assertIs(by_id["word.backstage.print.print.print"]["enabled"], False)
        self.assertNotIn("enabled", by_id["word.backstage.print.print.copies"])
        self.assertNotIn("enabled", by_id["word.backstage.info"])
        share = by_id["word.backstage.share"]
        self.assertEqual((share["kind"], share["enabled"]), ("backstagePage", False))
        self.assertFalse(any(r["id"].startswith("word.backstage.share.") for r in records))
        self.assertNotIn("Share", word.pressed)  # a disabled page is never opened
        self.assertIs(by_id["word.backstage.close"]["enabled"], False)
        self.assertNotIn("Close", word.pressed)


class RibbonMeasureWidths(unittest.TestCase):
    def _make_fake_env(self, tab_name, layouts_by_width, stuck_width=None):
        """Build fake launched/uia/win objects for --measure-widths tests."""
        state = {"width": 1920, "placed": 0, "tab": tab_name}

        lowers = {}
        tab_el = E("TabItem", tab_name, rect=(58, 48, 120, 78))
        tab_el.select = lambda: state.__setitem__("tab", tab_name)
        tabs_bar = E("Tab", "Ribbon Tabs", rect=(58, 48, 1850, 78), kids=[tab_el])

        def make_lower(width):
            w = stuck_width if stuck_width is not None else width
            if w in lowers:
                return lowers[w]
            groups = []
            x = 12
            for label, gw, ctrls, is_btn in layouts_by_width[w]:
                if is_btn:
                    groups.append(E("Button", label, rect=(x, 80, x + gw, 176)))
                else:
                    kids = []
                    cx = x + 4
                    for clabel, ctype, cw, ch in ctrls:
                        kids.append(E(ctype, clabel, rect=(cx, 84, cx + cw, 84 + ch)))
                        cx += cw + 2
                    groups.append(E("Group", label, rect=(x, 80, x + gw, 176), kids=kids))
                x += gw
            container = E("Group", tab_name, rect=(0, 78, w, 178), kids=groups)
            lowers[w] = E("Pane", "Lower Ribbon", rect=(0, 78, w, 178), kids=[container])
            return lowers[w]

        def make_root():
            lower = make_lower(state["width"])
            return E("Window", "Word", rect=(0, 0, state["width"], 1032), kids=[tabs_bar, lower])

        class FakeUia:
            def element(self, hwnd):
                return make_root()

        class FakeWin:
            def monitors(self):
                return [{"rect": (0, 0, 1920, 1080), "dpi": 96}]

            def place(self, hwnd, monitor):
                state["placed"] += 1
                state["width"] = 1920

            def resize_client(self, hwnd, monitor, width, height=1032):
                state["width"] = stuck_width if stuck_width is not None else width

            def client_size(self, hwnd):
                return (state["width"], 1032)

            def state(self, hwnd):
                return {
                    "zoomed": state["width"] == 1920,
                    "dpi": 96,
                    "window": (0, 0, state["width"], 1032),
                    "origin": (0, 0),
                    "monitor": 1,
                }

        class FakeLaunched:
            hwnd = 42
            app = object()

            def language(self):
                return 1033

            def check_alone(self):
                return None

            def close(self):
                return None

        return FakeLaunched(), FakeUia(), FakeWin(), state

    def test_parse_measure_widths_valid_and_invalid(self):
        self.assertEqual(cu.parse_measure_widths("1920, 1366, 1024, 800, 1024"), [1920, 1366, 1024, 800])
        for bad in ("", "abc", "1920,-5", "200", "5000"):
            with self.assertRaises(cu.Refused):
                cu.parse_measure_widths(bad)

    def test_measure_widths_verifies_achieved_width_and_restores_window(self):
        layouts = {
            1920: [
                ("Clipboard", 84, [("Paste", "SplitButton", 40, 68), ("Copy", "Button", 24, 24)], False),
                ("Font", 312, [("Bold", "Button", 24, 24), ("Italic", "Button", 24, 24)], False),
                ("Editing", 95, [("Find", "SplitButton", 64, 24), ("Replace", "Button", 64, 24)], False),
            ],
            1024: [
                ("Clipboard", 84, [("Paste", "SplitButton", 40, 68), ("Copy", "Button", 24, 24)], False),
                ("Font", 220, [("Bold", "Button", 24, 24), ("Italic", "Button", 24, 24)], False),
                ("Editing", 60, [], True),
            ],
        }
        launched, uia, win, state = self._make_fake_env("Home", layouts)
        args = cu.argparse.Namespace(app="word", tab="Home", all_tabs=False, backstage=False, options=False,
                                  panes=False, statusbar=False, dialogs=False, menus=False, state=None,
                                  expand=False, layout="classic", merge=False, fixture=None,
                                  measure_widths="1920,1024", out=None)
        real_sleep, real_inst, real_rep = cu.time.sleep, cu.installed_build, cu.reported_build
        cu.time.sleep = lambda s: None
        cu.installed_build = lambda: BUILD
        cu.reported_build = lambda app: BUILD
        try:
            records, problems, _ctx = cu.capture(args, launched, uia, win)
        finally:
            cu.time.sleep, cu.installed_build, cu.reported_build = real_sleep, real_inst, real_rep
        self.assertEqual(problems, [])
        doc = records[0]
        widths = doc["tabs"]["Home"]["widths"]
        self.assertEqual([w["achievedWidth"] for w in widths], [1920, 1024])
        self.assertEqual([g["state"] for g in widths[0]["groups"]], ["large", "large", "large"])
        self.assertEqual([g["state"] for g in widths[1]["groups"]], ["large", "medium", "collapsed"])
        self.assertGreaterEqual(state["placed"], 2)  # initial place + finally restore

        # Stuck width (reads 1920 twice) must be refused!
        launched2, uia2, win2, _ = self._make_fake_env("Home", layouts, stuck_width=1920)
        cu.time.sleep = lambda s: None
        cu.installed_build = lambda: BUILD
        cu.reported_build = lambda app: BUILD
        try:
            with self.assertRaises(cu.Refused) as ctx_err:
                cu.capture(args, launched2, uia2, win2)
        finally:
            cu.time.sleep, cu.installed_build, cu.reported_build = real_sleep, real_inst, real_rep
        self.assertIn("requested client width 1024", str(ctx_err.exception))

    def test_measure_widths_rejects_incomplete_group_read(self):
        layouts = {
            1920: [
                ("Clipboard", 84, [("Paste", "SplitButton", 40, 68)], False),
                ("Font", 312, [("Bold", "Button", 24, 24)], False),
                ("Editing", 95, [("Find", "SplitButton", 64, 24)], False),
            ],
            1024: [
                ("Clipboard", 84, [("Paste", "SplitButton", 40, 68)], False),
                ("Font", 220, [("Bold", "Button", 24, 24)], False),
            ],
        }
        launched, uia, win, _ = self._make_fake_env("Home", layouts)
        args = cu.argparse.Namespace(app="word", tab="Home", all_tabs=False, backstage=False, options=False,
                                  panes=False, statusbar=False, dialogs=False, menus=False, state=None,
                                  expand=False, layout="classic", merge=False, fixture=None,
                                  measure_widths="1920,1024", out=None)
        real_sleep, real_inst, real_rep = cu.time.sleep, cu.installed_build, cu.reported_build
        cu.time.sleep = lambda s: None
        cu.installed_build = lambda: BUILD
        cu.reported_build = lambda app: BUILD
        try:
            with self.assertRaises(cu.Refused) as ctx_err:
                cu.capture(args, launched, uia, win)
        finally:
            cu.time.sleep, cu.installed_build, cu.reported_build = real_sleep, real_inst, real_rep
        self.assertIn("incomplete group read", str(ctx_err.exception))
        self.assertIn("editing", str(ctx_err.exception).lower())

    def test_main_measure_widths_merge_retains_both_tabs(self):
        home_layouts = {
            1920: [("Clipboard", 84, [("Paste", "SplitButton", 40, 68)], False),
                   ("Font", 312, [("Bold", "Button", 24, 24)], False)],
            1024: [("Clipboard", 84, [("Paste", "SplitButton", 40, 68)], False),
                   ("Font", 220, [("Bold", "Button", 24, 24)], False)],
        }
        insert_layouts = {
            1920: [("Pages", 146, [("Cover Page", "MenuItem", 42, 68)], False),
                   ("Tables", 58, [("Table", "MenuItem", 42, 68)], False)],
            1024: [("Pages", 100, [("Cover Page", "MenuItem", 42, 68)], False),
                   ("Tables", 58, [("Table", "MenuItem", 42, 68)], False)],
        }
        real_sleep, real_inst, real_rep = cu.time.sleep, cu.installed_build, cu.reported_build
        cu.time.sleep = lambda s: None
        cu.installed_build = lambda: BUILD
        cu.reported_build = lambda app: BUILD
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = Path(tmp) / "scaling.json"
                l1, u1, w1, _ = self._make_fake_env("Home", home_layouts)
                rc1 = cu.main(
                    ["--app", "word", "--tab", "Home", "--measure-widths", "1920,1024", "--out", str(out_path)],
                    launcher=lambda app: l1, uia_factory=lambda: u1, win_factory=lambda: w1,
                )
                self.assertEqual(rc1, 0)
                l2, u2, w2, _ = self._make_fake_env("Insert", insert_layouts)
                rc2 = cu.main(
                    ["--app", "word", "--tab", "Insert", "--measure-widths", "1920,1024", "--merge", "--out", str(out_path)],
                    launcher=lambda app: l2, uia_factory=lambda: u2, win_factory=lambda: w2,
                )
                self.assertEqual(rc2, 0)
                saved = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(sorted(saved["tabs"].keys()), ["Home", "Insert"])
                # Round 1 finding 5: merging a capture from a different Office build must be refused.
                cu.installed_build = lambda: "16.0.99999.00001"
                cu.reported_build = lambda app: "16.0.99999.00001"
                l3, u3, w3, _ = self._make_fake_env("Insert", insert_layouts)
                rc3 = cu.main(
                    ["--app", "word", "--tab", "Insert", "--measure-widths", "1920,1024", "--merge", "--out", str(out_path)],
                    launcher=lambda app: l3, uia_factory=lambda: u3, win_factory=lambda: w3,
                )
                self.assertEqual(rc3, 1)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8"))["build"], BUILD)
        finally:
            cu.time.sleep, cu.installed_build, cu.reported_build = real_sleep, real_inst, real_rep


if __name__ == "__main__":
    unittest.main()
