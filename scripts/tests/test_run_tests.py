# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""The parallel test runner reports what its files did and leaves no process behind.

Each case runs `scripts/run-tests.py` over a throwaway folder of small test files, never over this folder, so the
runner is judged on results it cannot have arranged: a pass, a failure it must surface, a file that hangs with a
child of its own, and a pattern that matches nothing.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

RUNNER = Path(__file__).resolve().parents[1] / "run-tests.py"
RUNNER_SECONDS = 120  # far more than any case needs; past it the runner's whole tree is stopped
HANG_SECONDS = 90  # how long the hanging fixture and its child sleep when nothing stops them: a bound, not forever

PASSING = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n\n" \
          "    def test_b(self):\n        pass\n"
FAILING = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_wrong(self):\n" \
          "        self.assertEqual(1, 2, 'the fixture fails on purpose')\n"
HANGING = (
    "import subprocess, sys, time, unittest\n\n\nclass T(unittest.TestCase):\n    def test_hang(self):\n"
    f"        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep({HANG_SECONDS})'])\n"
    "        with open(__file__ + '.pid', 'w', encoding='utf-8') as fh:\n"
    "            fh.write(str(child.pid))\n"
    f"        time.sleep({HANG_SECONDS})\n"
)
LEAVING = (  # starts a child, records it, and ends without stopping it: once passing, once failing
    "import subprocess, sys, unittest\n\n\nclass T(unittest.TestCase):\n    def test_leave(self):\n"
    f"        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep({HANG_SECONDS})'])\n"
    "        with open(__file__ + '.pid', 'w', encoding='utf-8') as fh:\n"
    "            fh.write(str(child.pid))\n"
    "        self.assertTrue(PASSES, 'the fixture fails on purpose')\n"
)
WATCHING = (  # runs beside a LEAVING file and passes only if that file's child is gone while the run still goes on
    "import ctypes, os, pathlib, time, unittest\n\n\ndef alive(pid):\n"
    "    if os.name != 'nt':\n        try:\n            os.kill(pid, 0)\n        except ProcessLookupError:\n"
    "            return False\n        return True\n"
    "    k = ctypes.WinDLL('kernel32')\n    k.OpenProcess.restype = ctypes.c_void_p\n"
    "    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]\n"
    "    k.CloseHandle.argtypes = [ctypes.c_void_p]\n    h = k.OpenProcess(0x00100000, False, pid)\n"
    "    if not h:\n        return False\n    try:\n        return k.WaitForSingleObject(h, 0) == 0x102\n"
    "    finally:\n        k.CloseHandle(h)\n\n\nclass T(unittest.TestCase):\n    def test_watch(self):\n"
    "        mark = pathlib.Path(__file__).with_name('test_leave_ok.py.pid')\n"
    "        end = time.monotonic() + 30\n        while not mark.is_file() and time.monotonic() < end:\n"
    "            time.sleep(0.1)\n        time.sleep(0.3)\n        pid = int(mark.read_text(encoding='utf-8'))\n"
    "        while alive(pid) and time.monotonic() < end:\n            time.sleep(0.2)\n"
    "        self.assertFalse(alive(pid), 'the child outlived its file while the run went on')\n"
)
NO_BYTECODE = "import sys, unittest\n\n\nclass T(unittest.TestCase):\n    def test_flag(self):\n" \
              "        self.assertTrue(sys.dont_write_bytecode, 'the file was not started with -B')\n"


def stop_tree(pid):
    if os.name == "nt":
        taskkill = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "taskkill.exe")
        subprocess.run([taskkill, "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=30, check=False)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def alive(pid):
    """Whether a process is still running, without signalling it (os.kill(pid, 0) would end it on Windows)."""
    if os.name == "nt":
        import ctypes
        synchronize, timeout = 0x00100000, 0x00000102
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) == timeout
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def load_runner():
    """scripts/run-tests.py as a module, for the tests that change one of its constants."""
    spec = importlib.util.spec_from_file_location("run_tests_under_test", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(*args):
    """The runner's exit code and output; its whole tree is stopped if it outlives RUNNER_SECONDS."""
    extra = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    process = subprocess.Popen([sys.executable, "-B", str(RUNNER), *args], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                               errors="replace", **extra)
    try:
        out, _ = process.communicate(timeout=RUNNER_SECONDS)
    except subprocess.TimeoutExpired:
        stop_tree(process.pid)
        out, _ = process.communicate(timeout=30)
        raise AssertionError(f"the runner outlived {RUNNER_SECONDS} s:\n{out}") from None
    return process.returncode, out


def fixture(classes):
    """A test file whose classes each hold the named tests: {"A": ["test_a", ...], ...}."""
    return "import unittest\n\n\n" + "\n\n".join(
        f"class {cls}(unittest.TestCase):\n" + "".join(f"    def {name}(self):\n        pass\n\n" for name in names)
        for cls, names in classes.items())


INHERITED = ("import unittest\n\n\nclass Base(unittest.TestCase):\n    def test_shared(self):\n        pass\n\n\n"
             "class Child(Base):\n    pass\n")


class Shares(unittest.TestCase):
    """`--shard i/n` (D00 T03 §60): the shares together run every test once, weighed by the recorded seconds."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        (self.dir / "test_big.py").write_text(
            fixture({"Slow": ["test_s1", "test_s2"], "Quick": ["test_q1"], "Other": ["test_o1", "test_o2"]}),
            encoding="utf-8")
        (self.dir / "test_heirs.py").write_text(INHERITED, encoding="utf-8")
        for name in ("test_a.py", "test_b.py", "test_c.py"):
            (self.dir / name).write_text(fixture({"T": ["test_one", "test_two"]}), encoding="utf-8")

    def durations(self, data):
        (self.dir / "durations.json").write_text(json.dumps(data), encoding="utf-8")

    def record(self):
        return json.loads((self.dir / "durations.json").read_text(encoding="utf-8"))

    RECORD = {"files": {"test_big.py": 100, "test_heirs.py": 70, "test_a.py": 9, "test_b.py": 2},
              "classes": {"test_big.py": {"Slow": 50, "Quick": 5, "Other": 15},
                          "test_heirs.py": {"Base": 30, "Child": 40}}}

    def listed(self, share):
        code, out = run("-s", str(self.dir), "--shard", share, "--list")
        self.assertEqual(code, 0, out)
        return out.split()

    def executed(self, *args):
        """Every test id the runner ran with these arguments, read from its verbose output."""
        code, out = run("-s", str(self.dir), "-v", *args)
        self.assertEqual(code, 0, out)
        return sorted(re.findall(r"(?m)^(\w+) \((\w+\.\w+)\.\w+\)", out))

    def test_every_test_runs_in_exactly_one_share_whatever_the_number_of_shares(self):
        self.durations(self.RECORD)
        whole = self.executed()
        self.assertEqual(len(whole), 13)  # 5 in test_big, 2 in test_heirs (one inherited), 6 in the three small files
        for count in (1, 2, 4, 7):
            together = []
            for share in range(1, count + 1):
                together += self.executed("--shard", f"{share}/{count}")
            self.assertEqual(sorted(together), whole, count)

    def test_the_same_tree_and_record_give_the_same_shares(self):
        self.durations(self.RECORD)
        self.assertEqual([self.listed(f"{i}/3") for i in (1, 2, 3)], [self.listed(f"{i}/3") for i in (1, 2, 3)])

    def test_the_recorded_seconds_decide_the_shares(self):
        self.durations(self.RECORD)
        self.assertEqual([self.listed(f"{i}/2") for i in (1, 2)],
                         [["test_big.py::Slow", "test_big.py::Other", "test_a.py", "test_c.py"],  # 50 + 15 + 9 + 5
                          ["test_heirs.py::Child", "test_heirs.py::Base", "test_big.py::Quick", "test_b.py"]])  # 77
        changed = json.loads(json.dumps(self.RECORD))
        changed["classes"]["test_big.py"] = {"Slow": 1, "Quick": 59, "Other": 15}
        self.durations(changed)
        self.assertEqual(self.listed("1/2")[0], "test_big.py::Quick")
        self.assertEqual(self.listed("1/2"), ["test_big.py::Quick", "test_big.py::Other", "test_c.py", "test_b.py"])
        self.assertIn("test_big.py::Slow", self.listed("2/2"))  # the unit that led share 1 is now the lightest

    def test_a_class_added_or_renamed_since_the_record_still_runs(self):
        self.durations(self.RECORD)
        (self.dir / "test_big.py").write_text(
            fixture({"Renamed": ["test_s1", "test_s2"], "Quick": ["test_q1"], "Other": ["test_o1", "test_o2"],
                     "Added": ["test_new"]}), encoding="utf-8")
        together = self.executed("--shard", "1/2") + self.executed("--shard", "2/2")
        self.assertEqual(sorted(together), self.executed())
        self.assertIn(("test_new", "test_big.Added"), together)
        self.assertIn(("test_s1", "test_big.Renamed"), together)

    def test_a_class_that_only_inherits_its_tests_is_a_unit_of_its_own(self):
        self.durations(self.RECORD)
        together = self.executed("--shard", "1/2") + self.executed("--shard", "2/2")
        self.assertEqual(sorted(t for t in together if t[1].startswith("test_heirs.")),
                         [("test_shared", "test_heirs.Base"), ("test_shared", "test_heirs.Child")])

    def test_a_class_recorded_as_slow_is_dealt_into_parts_that_together_run_all_its_tests(self):
        record = json.loads(json.dumps(self.RECORD))
        record["classes"]["test_big.py"] = {"Slow": 150, "Quick": 5, "Other": 15}  # 150 s: three parts of a 2-test
        self.durations(record)                                                    # class can only be two
        units = self.listed("1/1")
        self.assertIn("test_big.py::Slow#1/2", units)
        self.assertIn("test_big.py::Slow#2/2", units)
        self.assertNotIn("test_big.py::Slow", units)
        (self.dir / "test_big.py").write_text(
            fixture({"Slow": [f"test_s{n}" for n in range(1, 8)], "Quick": ["test_q1"], "Other": ["test_o1"]}),
            encoding="utf-8")
        self.assertEqual(sorted(u for u in self.listed("1/1") if "Slow" in u),
                         ["test_big.py::Slow#1/3", "test_big.py::Slow#2/3", "test_big.py::Slow#3/3"])
        together = []
        for share in (1, 2, 3):
            together += self.executed("--shard", f"{share}/3")
        self.assertEqual(sorted(together), self.executed())
        self.assertEqual(sum(1 for test, cls in together if cls == "test_big.Slow"), 7)
        self.assertGreater(len({share for share in (1, 2, 3)
                                if any("Slow#" in u for u in self.listed(f"{share}/3"))}), 1)

    def test_a_file_the_record_does_not_know_runs_whole(self):
        self.durations({"files": {}, "classes": {}})
        units = self.listed("1/1")
        self.assertEqual(sorted(units), ["test_a.py", "test_b.py", "test_big.py", "test_c.py", "test_heirs.py"])

    def test_without_a_record_the_shares_still_cover_every_file(self):
        self.assertEqual(sorted(self.listed("1/2") + self.listed("2/2")),
                         ["test_a.py", "test_b.py", "test_big.py", "test_c.py", "test_heirs.py"])

    def test_a_share_that_does_not_exist_is_a_usage_error(self):
        for bad in ("0/4", "5/4", "x", "2", "1/0", "-1/2"):
            code, out = run("-s", str(self.dir), "--shard", bad)
            self.assertEqual(code, 2, bad + out)
            self.assertIn("--shard takes I/N", out, bad)

    def test_a_record_that_names_a_missing_file_or_is_malformed_is_refused(self):
        self.durations({"files": {"test_gone.py": 3}, "classes": {}})
        code, out = run("-s", str(self.dir), "--shard", "1/2")
        self.assertEqual(code, 2, out)
        self.assertIn("test_gone.py", out)
        self.assertIn("--record-durations", out)
        for bad in ('{"files": {}}', '{"files": {"test_a.py": "slow"}, "classes": {}}', "not json", "[]"):
            (self.dir / "durations.json").write_text(bad, encoding="utf-8")
            code, out = run("-s", str(self.dir), "--shard", "1/2")
            self.assertEqual(code, 2, bad + out)
            self.assertIn("durations.json", out, bad)

    def test_recording_writes_every_file_run_and_keeps_the_rest(self):
        self.durations({"files": {"test_a.py": 999, "test_c.py": 999}, "classes": {}})
        code, out = run("-s", str(self.dir), "-p", "test_[ab]*.py", "--record-durations")
        self.assertEqual(code, 0, out)
        first = self.record()
        self.assertEqual(sorted(first["files"]), ["test_a.py", "test_b.py", "test_big.py", "test_c.py"])
        self.assertEqual(first["files"]["test_c.py"], 999)          # not run this time: kept as it was
        self.assertLess(first["files"]["test_a.py"], 60)            # run: its measured seconds replaced the old
        self.assertEqual(first["classes"], {})                      # nothing here is slow enough to split
        code, out = run("-s", str(self.dir), "-p", "test_[ab]*.py", "--record-durations")
        self.assertEqual(code, 0, out)
        second = self.record()
        self.assertEqual((sorted(second["files"]), second["classes"]), (sorted(first["files"]), first["classes"]))
        self.assertEqual(list(self.dir.glob(".durations-*")), [])   # no temporary file left behind

    def test_recording_drops_a_file_that_is_gone_and_the_shares_work_again(self):
        self.durations({"files": {"test_gone.py": 3, "test_a.py": 999, "test_c.py": 7},
                        "classes": {"test_gone.py": {"T": 3}}})
        self.assertEqual(run("-s", str(self.dir), "--shard", "1/2", "--list")[0], 2)  # refused while it is stale
        code, out = run("-s", str(self.dir), "-p", "test_a.py", "--record-durations")
        self.assertEqual(code, 0, out)
        record = self.record()
        self.assertEqual((sorted(record["files"]), record["classes"]), (["test_a.py", "test_c.py"], {}))
        self.assertEqual(record["files"]["test_c.py"], 7)
        self.assertEqual(run("-s", str(self.dir), "--shard", "1/2", "--list")[0], 0)

    def test_a_failed_run_records_nothing(self):
        self.durations({"files": {"test_a.py": 999}, "classes": {}})
        (self.dir / "test_b.py").write_text(FAILING, encoding="utf-8")
        code, out = run("-s", str(self.dir), "--record-durations")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.record(), {"files": {"test_a.py": 999}, "classes": {}})
        self.assertNotIn("durations:", out)

    def test_a_slow_file_is_recorded_class_by_class_from_what_ran(self):
        slow = ("import time, unittest\n\n\nclass Sleeper(unittest.TestCase):\n    def test_wait(self):\n"
                "        time.sleep(0.4)\n\n\nclass Brisk(unittest.TestCase):\n    def test_wait(self):\n"
                "        time.sleep(0.05)\n")
        (self.dir / "test_slow.py").write_text(slow, encoding="utf-8")
        runner = load_runner()
        with mock.patch.object(runner, "SPLIT_OVER", 0.2), mock.patch.object(runner, "DEFAULT_START", self.dir):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.main(["-s", str(self.dir), "-p", "test_slow.py", "--record-durations"]), 0)
        classes = self.record()["classes"]["test_slow.py"]
        self.assertEqual(sorted(classes), ["Brisk", "Sleeper"])
        self.assertGreaterEqual(classes["Sleeper"], 0.4)
        self.assertLess(classes["Brisk"], classes["Sleeper"])

    def test_recording_and_a_share_cannot_be_asked_for_together(self):
        code, out = run("-s", str(self.dir), "--shard", "1/2", "--record-durations")
        self.assertEqual(code, 2, out)


class RunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def test_passing_files_exit_zero_with_their_counts(self):
        self.write("test_one.py", PASSING)
        self.write("test_two.py", PASSING)
        code, out = run("-s", str(self.dir), "-j", "2")
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 4 tests in 2 files", out)
        self.assertRegex(out, r"(?m)^ok +test_one\.py +\d+\.\d s  2 tests$")
        self.assertTrue(out.rstrip().endswith("OK"), out)

    def test_a_failing_file_fails_the_run_and_shows_its_output(self):
        self.write("test_good.py", PASSING)
        self.write("test_bad.py", FAILING)
        code, out = run("-s", str(self.dir))
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test_bad.py (FAIL)", out)
        self.assertIn("the fixture fails on purpose", out)
        self.assertRegex(out, r"(?m)^ok +test_good\.py")
        self.assertNotIn("===== test_good.py", out)  # a passing file's output is shown only with -v

    def test_verbose_shows_every_file(self):
        self.write("test_good.py", PASSING)
        code, out = run("-s", str(self.dir), "-v")
        self.assertEqual(code, 0, out)
        self.assertIn("===== test_good.py: ok =====", out)
        self.assertIn("test_a", out)

    def test_a_file_past_its_timeout_is_stopped_with_its_children(self):
        self.write("test_hang.py", HANGING)
        pid_file = self.dir / "test_hang.py.pid"
        began = time.monotonic()
        code, out = run("-s", str(self.dir), "--timeout", "8")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test_hang.py (TIMEOUT)", out)
        self.assertLess(time.monotonic() - began, HANG_SECONDS - 10, "the runner waited for the hang to end")
        self.assertTrue(pid_file.is_file(), f"the fixture never started its child:\n{out}")
        child = int(pid_file.read_text(encoding="utf-8"))
        self.addCleanup(stop_tree, child)
        deadline = time.monotonic() + 15
        while alive(child) and time.monotonic() < deadline:
            time.sleep(0.2)
        self.assertFalse(alive(child), "the hanging file's own child outlived the runner's stop")

    def test_a_child_left_by_a_file_that_ended_is_stopped(self):
        for passes, code_wanted in ((True, 0), (False, 1)):
            with self.subTest(passes=passes):
                name = f"test_leave_{'ok' if passes else 'bad'}.py"
                self.write(name, f"PASSES = {passes}\n" + LEAVING)
                code, out = run("-s", str(self.dir), "-p", name)
                self.assertEqual(code, code_wanted, out)
                child = int((self.dir / (name + ".pid")).read_text(encoding="utf-8"))
                self.addCleanup(stop_tree, child)
                deadline = time.monotonic() + 15
                while alive(child) and time.monotonic() < deadline:
                    time.sleep(0.2)
                self.assertFalse(alive(child), "a child outlived the test file that started it")

    def test_a_left_child_ends_with_its_file_not_with_the_run(self):
        # Closing the runner ends every job anyway, so only a file still running can tell when the child ended.
        self.write("test_leave_ok.py", "PASSES = True\n" + LEAVING)
        self.write("test_watch.py", WATCHING)
        code, out = run("-s", str(self.dir), "-j", "2")
        pid_file = self.dir / "test_leave_ok.py.pid"
        if pid_file.is_file():
            self.addCleanup(stop_tree, int(pid_file.read_text(encoding="utf-8")))
        self.assertEqual(code, 0, out)

    def test_no_bytecode_is_passed_on_to_every_file(self):
        self.write("test_flag.py", NO_BYTECODE)
        code, out = run("-s", str(self.dir))  # run() starts the runner with -B
        self.assertEqual(code, 0, out)
        self.assertFalse(list(self.dir.rglob("*.pyc")), "a file run under -B wrote bytecode")

    def test_no_matching_file_is_a_usage_error(self):
        self.write("test_one.py", PASSING)
        code, out = run("-s", str(self.dir), "-p", "nothing_*.py")
        self.assertEqual(code, 2, out)
        self.assertIn("no test file matches", out)

    def test_list_names_the_files_largest_first_and_runs_nothing(self):
        self.write("test_a_small.py", PASSING)  # first by name, so an order by name fails this case
        self.write("test_z_large.py", PASSING + "# " + "x" * 400 + "\n")
        code, out = run("-s", str(self.dir), "--list")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.split(), ["test_z_large.py", "test_a_small.py"])


REPO = Path(__file__).resolve().parents[2]
TESTS_DIR = Path(__file__).resolve().parent
TEMP_CALLS = {"TemporaryDirectory", "mkdtemp", "gettempdir"}
PATH_WRAPPERS = {"Path", "PurePath", "PurePosixPath", "str"}


def _path_root(node):
    """Unwrap chained path operations (`/`, `.parent`, `.name`, `Path(...)`, `str(...)`, `.resolve()`) to the base."""
    import ast
    cur = node
    for _ in range(32):
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
            cur = cur.left
        elif isinstance(cur, ast.Attribute) and cur.attr in {"parent", "name"}:
            cur = cur.value
        elif isinstance(cur, ast.Call):
            if isinstance(cur.func, ast.Attribute) and cur.func.attr in PATH_WRAPPERS and cur.args:
                cur = cur.args[0]
            elif isinstance(cur.func, ast.Attribute) and cur.func.attr in {"resolve", "absolute", "expanduser", "as_posix"}:
                cur = cur.func.value
            elif isinstance(cur.func, ast.Name) and cur.func.id in PATH_WRAPPERS and cur.args:
                cur = cur.args[0]
            else:
                break
        else:
            break
    return cur


def _is_temp_expr(node, temp_vars, temp_attrs, temp_funcs):
    """True ONLY when `node`'s path root is positively proven to derive from a `tempfile` directory in this scope."""
    import ast
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        return isinstance(first, ast.FormattedValue) and _is_temp_expr(first.value, temp_vars, temp_attrs, temp_funcs)
    root = _path_root(node)
    if isinstance(root, ast.Call):
        func = root.func
        if isinstance(func, ast.Name) and (func.id in TEMP_CALLS or func.id in temp_funcs):
            return True
        if isinstance(func, ast.Attribute) and (func.attr in TEMP_CALLS or func.attr in temp_funcs):
            return True
        return False
    if isinstance(root, ast.Name):
        return root.id in temp_vars
    if isinstance(root, ast.Attribute) and isinstance(root.value, ast.Name) and root.value.id in {"self", "cls"}:
        return root.attr in temp_attrs
    return False


def _scan_path_arg(call, os_names, ast_names, glob_mod_names, walk_names, glob_fn_names):
    """Return `(is_scan, path_node)` for a `glob`/`rglob`/`iglob`/`walk` call (`path_node` is None if missing)."""
    import ast
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in {"glob", "rglob"}:
        if isinstance(func.value, ast.Name) and func.value.id in glob_mod_names:
            arg = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == "pathname"), None)
            return True, arg
        return True, func.value
    if isinstance(func, ast.Attribute) and func.attr == "iglob" and isinstance(func.value, ast.Name) and func.value.id in glob_mod_names:
        arg = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == "pathname"), None)
        return True, arg
    if isinstance(func, ast.Attribute) and func.attr == "walk":
        if isinstance(func.value, ast.Name) and func.value.id in ast_names:
            return False, None
        if isinstance(func.value, ast.Name) and func.value.id in os_names:
            arg = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == "top"), None)
            return True, arg
        return True, func.value
    if isinstance(func, ast.Name) and func.id in (walk_names | glob_fn_names):
        kw_name = "top" if func.id in walk_names else "pathname"
        arg = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == kw_name), None)
        return True, arg
    return False, None


def _direct_stmts(stmts):
    """Yield every non-def statement inside `stmts` (descending through `ExceptHandler`, `match_case`, etc.)."""
    import ast
    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.stmt):
            yield node
        for child in ast.iter_child_nodes(node):
            yield from visit(child)
    for stmt in stmts:
        yield from visit(stmt)


def _direct_calls(stmts):
    import ast
    out = []
    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Call):
            out.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)
    for stmt in stmts:
        visit(stmt)
    return out


def _propagate_temp_locals(stmts, temp_vars, temp_attrs, temp_funcs, allow_self_attrs=False, cls_nontemp_attrs=None):
    """Collect variables (and optionally `self.<attr>`) positively proven temp in `stmts`.

    Any other binding (`for`, `AnnAssign`, `AugAssign`, walrus `:=`, tuple unpacking, `del`, `except as`, `import`,
    nested `def`/`class`, or `setattr`) to a name or `self.<attr>` taints it non-temp so rebinding never hides a scan.
    """
    import ast
    flat = list(_direct_stmts(stmts))
    nontemp_vars = set()

    def walk_expr(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        yield node
        for child in ast.iter_child_nodes(node):
            yield from walk_expr(child)

    for _ in range(4):
        before = (len(temp_vars), len(temp_attrs), len(nontemp_vars))
        proven_stores = set()
        for stmt in flat:
            if isinstance(stmt, ast.With):
                for item in stmt.items:
                    if isinstance(item.optional_vars, ast.Name) and _is_temp_expr(item.context_expr, temp_vars, temp_attrs, temp_funcs):
                        temp_vars.add(item.optional_vars.id)
                        proven_stores.add(id(item.optional_vars))
            elif isinstance(stmt, ast.Assign):
                if _is_temp_expr(stmt.value, temp_vars, temp_attrs, temp_funcs):
                    for target in stmt.targets:
                        if isinstance(target, ast.Name):
                            temp_vars.add(target.id)
                            proven_stores.add(id(target))
                        elif allow_self_attrs and isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in {"self", "cls"}:
                            temp_attrs.add(target.attr)
                            proven_stores.add(id(target))
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                if _is_temp_expr(stmt.value, temp_vars, temp_attrs, temp_funcs):
                    target = stmt.target
                    if isinstance(target, ast.Name):
                        temp_vars.add(target.id)
                        proven_stores.add(id(target))
                    elif allow_self_attrs and isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in {"self", "cls"}:
                        temp_attrs.add(target.attr)
                        proven_stores.add(id(target))
        # Taint any name or self.<attr> bound/deleted anywhere else in this scope.
        for stmt in flat:
            for sub in walk_expr(stmt):
                if id(sub) in proven_stores:
                    continue
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, (ast.Store, ast.Del)):
                    nontemp_vars.add(sub.id)
                elif isinstance(sub, ast.Attribute) and isinstance(sub.ctx, (ast.Store, ast.Del)):
                    if isinstance(sub.value, ast.Name) and sub.value.id in {"self", "cls"} and cls_nontemp_attrs is not None:
                        cls_nontemp_attrs.add(sub.attr)
                elif isinstance(sub, ast.ExceptHandler) and sub.name:
                    nontemp_vars.add(sub.name)
                elif isinstance(sub, (ast.Import, ast.ImportFrom)):
                    for alias in sub.names:
                        nontemp_vars.add(alias.asname or alias.name.split(".")[0])
                elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "setattr" and len(sub.args) >= 2:
                    if isinstance(sub.args[1], ast.Constant) and isinstance(sub.args[1].value, str) and cls_nontemp_attrs is not None:
                        cls_nontemp_attrs.add(sub.args[1].value)
        temp_vars -= nontemp_vars
        if cls_nontemp_attrs is not None:
            temp_attrs -= cls_nontemp_attrs
        if (len(temp_vars), len(temp_attrs), len(nontemp_vars)) == before:
            break


def _file_scans_repo(tree):
    """Fail-closed AST check: True when any `glob`/`rglob`/`iglob`/`walk` call is not positively proven temp-dir-only."""
    import ast
    os_names, ast_names, glob_mod_names, walk_names, glob_fn_names = {"os"}, {"ast"}, {"glob"}, set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    os_names.add(alias.asname or alias.name)
                elif alias.name == "ast":
                    ast_names.add(alias.asname or alias.name)
                elif alias.name == "glob":
                    glob_mod_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name == "walk":
                    walk_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "glob":
            for alias in node.names:
                if alias.name in {"glob", "iglob"}:
                    glob_fn_names.add(alias.asname or alias.name)

    # Identify helpers whose every Return expression is positively proven temp.
    temp_funcs = set()
    for _ in range(3):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tv = set()
                _propagate_temp_locals(node.body, tv, set(), temp_funcs)
                rets = [sub.value for sub in ast.walk(node) if isinstance(sub, ast.Return) and sub.value is not None]
                if rets and all(_is_temp_expr(rv, tv, set(), temp_funcs) for rv in rets):
                    temp_funcs.add(node.name)

    # Collect per-class proven-temp attributes (never trusting an attribute assigned a non-temp value).
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    cls_temp = {}
    cls_nontemp = {}
    for cls in classes:
        ta, nta = set(), set()
        for stmt in cls.body:
            if isinstance(stmt, ast.Assign):
                ok = _is_temp_expr(stmt.value, set(), set(), temp_funcs)
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        (ta if ok else nta).add(target.id)
        for _ in range(3):
            for item in cls.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _propagate_temp_locals(item.body, set(), ta, temp_funcs, allow_self_attrs=True, cls_nontemp_attrs=nta)
        cls_temp[cls.name] = ta - nta
        cls_nontemp[cls.name] = nta
    for cls in classes:
        for base in cls.bases:
            bn = base.id if isinstance(base, ast.Name) else (base.attr if isinstance(base, ast.Attribute) else None)
            if bn in cls_temp:
                cls_temp[cls.name] = (cls_temp[cls.name] | cls_temp[bn]) - (cls_nontemp[cls.name] | cls_nontemp[bn])

    # Collect method parameters proven temp across all local calls (e.g. `self.addCleanup(self.unlock, holder)`).
    method_temp_params = {}
    for cls in classes:
        ta = cls_temp[cls.name]
        call_arg_temp = {}
        for item in cls.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tv = set()
                _propagate_temp_locals(item.body, tv, ta, temp_funcs)
                for call in _direct_calls(item.body):
                    fn = call.func
                    if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in {"self", "cls"}:
                        if fn.attr == "addCleanup" and call.args:
                            cb = call.args[0]
                            if isinstance(cb, ast.Attribute) and isinstance(cb.value, ast.Name) and cb.value.id in {"self", "cls"}:
                                for idx, arg in enumerate(call.args[1:]):
                                    call_arg_temp.setdefault((cb.attr, idx), []).append(_is_temp_expr(arg, tv, ta, temp_funcs))
                        else:
                            for idx, arg in enumerate(call.args):
                                call_arg_temp.setdefault((fn.attr, idx), []).append(_is_temp_expr(arg, tv, ta, temp_funcs))
        for item in cls.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = [a.arg for a in item.args.args]
                if params and params[0] in {"self", "cls"}:
                    params = params[1:]
                proven = set()
                for idx, pname in enumerate(params):
                    checks = call_arg_temp.get((item.name, idx))
                    if checks and all(checks):
                        proven.add(pname)
                if proven:
                    method_temp_params[(cls.name, item.name)] = proven

    def _walk_direct(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        yield node
        for child in ast.iter_child_nodes(node):
            yield from _walk_direct(child)

    def _exprs_have_unproven_scan(exprs, tv, ta):
        safe_funcs = set()
        for expr in exprs:
            for sub in _walk_direct(expr):
                if isinstance(sub, ast.Call):
                    is_scan, path_node = _scan_path_arg(sub, os_names, ast_names, glob_mod_names, walk_names, glob_fn_names)
                    if is_scan:
                        if path_node is None or not _is_temp_expr(path_node, tv, ta, temp_funcs):
                            return True
                        safe_funcs.add(id(sub.func))
        for expr in exprs:
            for sub in _walk_direct(expr):
                if id(sub) in safe_funcs:
                    continue
                if isinstance(sub, ast.Name) and sub.id in (walk_names | glob_fn_names):
                    return True
                if isinstance(sub, ast.Attribute):
                    if sub.attr in {"glob", "rglob"}:
                        return True
                    if sub.attr == "walk" and not (isinstance(sub.value, ast.Name) and sub.value.id in ast_names):
                        return True
                    if sub.attr == "iglob" and isinstance(sub.value, ast.Name) and sub.value.id in glob_mod_names:
                        return True
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "getattr" and len(sub.args) >= 2:
                    attr_arg = sub.args[1]
                    if isinstance(attr_arg, ast.Constant) and attr_arg.value in {"walk", "glob", "rglob", "iglob"}:
                        return True
        return False

    def _direct_nested_defs(stmts):
        """Yield every FunctionDef/AsyncFunctionDef/ClassDef inside `stmts` (descending through `ExceptHandler`, `match_case`, etc.)."""
        def visit(node):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield node
                return
            for child in ast.iter_child_nodes(node):
                yield from visit(child)
        for stmt in stmts:
            yield from visit(stmt)

    def scope_has_unproven_scan(stmts, parent_tv, ta, cls_name=None):
        tv = set(parent_tv)
        _propagate_temp_locals(stmts, tv, ta, temp_funcs)
        if _exprs_have_unproven_scan(list(_direct_stmts(stmts)), tv, ta):
            return True
        for defn in _direct_nested_defs(stmts):
            if isinstance(defn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                header_exprs = [
                    *defn.decorator_list,
                    *defn.args.defaults,
                    *(d for d in defn.args.kw_defaults if d is not None),
                ]
                if _exprs_have_unproven_scan(header_exprs, tv, ta):
                    return True
                fn_tv = set(tv) | method_temp_params.get((cls_name, defn.name), set())
                if scope_has_unproven_scan(defn.body, fn_tv, ta, cls_name=cls_name):
                    return True
            elif isinstance(defn, ast.ClassDef):
                header_exprs = [*defn.decorator_list, *defn.bases, *(kw.value for kw in defn.keywords)]
                if _exprs_have_unproven_scan(header_exprs, tv, ta):
                    return True
                cta = cls_temp.get(defn.name, set())
                if scope_has_unproven_scan(defn.body, tv, cta, cls_name=defn.name):
                    return True
        return False

    return scope_has_unproven_scan(tree.body, set(), set())


def scanning_tests(folder=TESTS_DIR):
    """Test filenames in `folder` that glob or walk non-temp (repository) folders (fail-closed AST proof)."""
    import ast
    found = set()
    for path in sorted(folder.glob("test_*.py")):
        if path.name == Path(__file__).name:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError:
            continue
        if _file_scans_repo(tree):
            found.add(path.name)
    return found


def missing_from_manifest(folder, manifest_tests):
    return sorted(scanning_tests(folder) - set(manifest_tests))


def _section_slice(text, heading):
    start = text.index(heading)
    rest = text[start + len(heading):]
    next_h = rest.find("\n### ")
    return heading + (rest if next_h == -1 else rest[:next_h])


class TreeChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_every_scanning_test_in_repository_is_listed_in_tree_checks(self):
        manifest = json.loads((TESTS_DIR / "tree_checks.json").read_text(encoding="utf-8"))
        listed = set(manifest["tests"])
        self.assertEqual(missing_from_manifest(TESTS_DIR, listed), [])
        for name in listed:
            self.assertTrue((TESTS_DIR / name).is_file(), f"stale entry in tree_checks.json: {name}")
        # Production manifest must include test_check_spdx.py and the working-tree SPDX licence gate command.
        self.assertIn("test_check_spdx.py", listed)
        cmd_argvs = [c["argv"] for c in manifest.get("commands", [])]
        self.assertIn(["python", "scripts/check-spdx.py", "--working-tree"], cmd_argvs)
        # Removing a real scoped check (.claude/skills or .claude/agents) from the manifest must be caught.
        for real_scoped in ("test_no_worktrees.py", "test_verify_agent_tiers.py", "test_one_containment.py"):
            self.assertIn(real_scoped, listed)
            self.assertIn(real_scoped, missing_from_manifest(TESTS_DIR, listed - {real_scoped}))

    def test_unlisted_scanning_test_in_fixture_is_caught(self):
        self.write("test_ok.py", PASSING)
        self.write("test_extra_scan.py", "from pathlib import Path\nREPO = Path('.')\n"
                   "tools = REPO / 'scripts'\nfor p in tools.rglob('*.py'):\n    pass\n")
        self.write("test_walk_import.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "for _ in walk(REPO / 'scripts'):\n    pass\n")
        self.write("test_walk_kwarg.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "for _ in walk(top=REPO / 'scripts'):\n    pass\n")
        self.write("test_os_walk_kwarg.py", "import os\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "for _ in os.walk(top=REPO / 'scripts'):\n    pass\n")
        self.write("test_walk_resolved.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "for _ in walk(top=(REPO / 'scripts').resolve()):\n    pass\n")
        self.write("test_walk_fstring.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "for _ in walk(f'{REPO}/scripts'):\n    pass\n")
        self.write("test_walk_repo_self_attr.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "class C:\n    folder = 'scripts'\n    def run(self):\n        list(walk(REPO / self.folder))\n")
        self.write("test_walk_class_repo_attr.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "class C:\n    repo = REPO\n    def run(self):\n        list(walk(self.repo / 'scripts'))\n")
        self.write("test_walk_helper_repo.py", "from os import walk\nfrom pathlib import Path\nREPO = Path('.')\n"
                   "def get_repo():\n    return REPO\nlist(walk(get_repo() / 'scripts'))\n")
        self.write("test_walk_helper_arg.py", "from os import walk\nfrom pathlib import Path\n"
                   "def inventory(folder):\n    return list(walk(folder))\n"
                   "class C:\n    def test_scan(self):\n        inventory(Path(__file__).resolve().parents[2] / 'scripts')\n")
        self.write("test_walk_kwonly_helper.py", "from os import walk\nfrom pathlib import Path\n"
                   "def inventory(*, folder):\n    return list(walk(folder))\n"
                   "class C:\n    def test_scan(self):\n        inventory(folder=Path(__file__).resolve().parents[2] / 'scripts')\n")
        self.write("test_walk_nested_fn.py", "import os\nfrom pathlib import Path\n"
                   "class C:\n    def test_scan(self):\n        def inventory():\n"
                   "            return list(os.walk(Path(__file__).resolve().parents[2] / 'scripts'))\n"
                   "        inventory()\n")
        self.write("test_walk_shadowed_nested_helper.py", "from os import walk\nfrom pathlib import Path\n"
                   "class C:\n    def test_first(self):\n        def inventory(*, folder):\n            return folder.name\n"
                   "        inventory(folder=Path('x'))\n"
                   "    def test_second(self):\n        def inventory(*, folder):\n            return list(walk(folder))\n"
                   "        inventory(folder=Path(__file__).resolve().parents[2] / 'scripts')\n")
        self.write("test_walk_class_method_does_not_shadow_module_helper.py", "from os import walk\nfrom pathlib import Path\n"
                   "def inventory(folder):\n    return list(walk(folder))\n"
                   "class C:\n    def inventory(self, folder):\n        return folder.name\n"
                   "    def test_scan(self):\n        inventory(Path(__file__).resolve().parents[2] / 'scripts')\n")
        self.write("test_walk_inherited_mixin_helper.py", "from os import walk\nfrom pathlib import Path\n"
                   "REPO = Path('.')\n"
                   "class Mixin:\n    def inventory(self, folder):\n        return list(walk(folder))\n"
                   "class C(Mixin):\n    def test_scan(self):\n        self.inventory(REPO / 'scripts')\n")
        self.write("test_walk_diamond_mro.py", "from os import walk\nfrom pathlib import Path\n"
                   "REPO = Path('.')\n"
                   "class Base:\n    def inventory(self, folder):\n        return folder.name\n"
                   "class Left(Base):\n    pass\n"
                   "class Right(Base):\n    def inventory(self, folder):\n        return list(walk(folder))\n"
                   "class C(Left, Right):\n    def test_scan(self):\n        self.inventory(REPO / 'scripts')\n")
        self.write("test_walk_diamond_super.py", "from os import walk\nfrom pathlib import Path\n"
                   "REPO = Path('.')\n"
                   "class Base:\n    def inventory(self, folder):\n        return folder.name\n"
                   "class Left(Base):\n    def run_check(self, folder):\n        return super().inventory(folder)\n"
                   "class Right(Base):\n    def inventory(self, folder):\n        return list(walk(folder))\n"
                   "class C(Left, Right):\n    def test_scan(self):\n        self.run_check(REPO / 'scripts')\n")
        self.write("test_walk_partial.py", "from functools import partial\nfrom os import walk\nfrom pathlib import Path\n"
                   "REPO = Path('.')\n"
                   "class C:\n    def test_scan(self):\n        inventory = partial(walk, REPO / 'scripts')\n"
                   "        list(inventory())\n")
        self.write("test_walk_bound_rglob.py", "from pathlib import Path\n"
                   "class C:\n    def test_scan(self):\n"
                   "        scan = (Path(__file__).resolve().parents[2] / 'scripts').rglob\n"
                   "        list(scan('*.py'))\n")
        self.write("test_walk_path_walk.py", "from pathlib import Path\n"
                   "class C:\n    def test_scan(self):\n"
                   "        list(Path('scripts').walk())\n")
        self.write("test_walk_class_body.py", "from pathlib import Path\n"
                   "class C:\n    files = list(Path('scripts').rglob('*.py'))\n"
                   "    def test_scan(self):\n        assert self.files\n")
        self.write("test_walk_conditional_class.py", "from pathlib import Path\nimport sys\n"
                   "try:\n    import os\nexcept ImportError:\n    pass\nelse:\n    if sys.platform:\n"
                   "        class C:\n            def test_scan(self):\n"
                   "                list(Path('scripts').rglob('*.py'))\n")
        self.write("test_walk_except_handler_class.py", "from pathlib import Path\n"
                   "try:\n    import posix\nexcept ImportError:\n"
                   "    class C:\n        def test_scan(self):\n"
                   "            list(Path('scripts').rglob('*.py'))\n")
        self.write("test_walk_rebound_for_loop.py", "from pathlib import Path\nfrom tempfile import gettempdir\n"
                   "class C:\n    def test_scan(self):\n        root = Path(gettempdir())\n"
                   "        for root in [Path('scripts')]:\n            list(root.rglob('*.py'))\n")
        self.write("test_temp_self_repo_not_flagged.py", "import tempfile\nfrom pathlib import Path\n"
                   "class C:\n    def setUp(self):\n        self.tmp = tempfile.TemporaryDirectory()\n"
                   "        self.repo = Path(self.tmp.name)\n    def run(self):\n"
                   "        list((self.repo / 'scripts').glob('*.py'))\n")
        self.write("test_local_root_and_temp_self_root_not_flagged.py", "import tempfile\nfrom pathlib import Path\n"
                   "REPO = Path('.')\n"
                   "def helper():\n    root = REPO\n    return str(root)\n"
                   "class C:\n    def setUp(self):\n        tmp = tempfile.TemporaryDirectory()\n"
                   "        self.root = Path(tmp.name)\n    def test_fixture(self):\n"
                   "        list(self.root.glob('*'))\n")
        self.assertEqual(
            missing_from_manifest(self.dir, {"test_ok.py"}),
            [
                "test_extra_scan.py",
                "test_os_walk_kwarg.py",
                "test_walk_bound_rglob.py",
                "test_walk_class_body.py",
                "test_walk_class_method_does_not_shadow_module_helper.py",
                "test_walk_class_repo_attr.py",
                "test_walk_conditional_class.py",
                "test_walk_diamond_mro.py",
                "test_walk_diamond_super.py",
                "test_walk_except_handler_class.py",
                "test_walk_fstring.py",
                "test_walk_helper_arg.py",
                "test_walk_helper_repo.py",
                "test_walk_import.py",
                "test_walk_inherited_mixin_helper.py",
                "test_walk_kwarg.py",
                "test_walk_kwonly_helper.py",
                "test_walk_nested_fn.py",
                "test_walk_partial.py",
                "test_walk_path_walk.py",
                "test_walk_rebound_for_loop.py",
                "test_walk_repo_self_attr.py",
                "test_walk_resolved.py",
                "test_walk_shadowed_nested_helper.py",
            ],
        )

    def test_tree_checks_runs_only_listed_checks_and_fails_on_either_listed_check(self):
        self.write("test_first.py", PASSING)
        self.write("test_second.py", PASSING)
        self.write("test_unlisted_bad.py", FAILING)
        manifest = {"tests": {"test_first.py": "first check", "test_second.py": "second check"}, "commands": []}
        self.write("tree_checks.json", json.dumps(manifest))

        code, out = run("-s", str(self.dir), "--tree-checks", "--list")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), ["test_first.py", "test_second.py"])

        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 4 tests in 2 files", out)
        self.assertIn("test_first.py", out)
        self.assertIn("test_second.py", out)
        self.assertNotIn("test_unlisted_bad.py", out)

        # Make each listed check fail in turn and confirm its name and exit 1.
        self.write("test_first.py", FAILING)
        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test_first.py (FAIL)", out)

        self.write("test_first.py", PASSING)
        self.write("test_second.py", FAILING)
        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test_second.py (FAIL)", out)

    def test_tree_checks_refuses_stale_and_zero_test_entries(self):
        self.write("test_empty.py", "# no unittest.TestCase here\n")
        self.write("tree_checks.json", json.dumps({"tests": {"test_missing.py": "gone"}, "commands": []}))
        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 2, out)
        self.assertIn("test_missing.py", out)

        self.write("tree_checks.json", json.dumps({"tests": {"test_empty.py": "empty"}, "commands": []}))
        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 1, out)
        self.assertIn("0 tests", out)
        self.assertIn("FAILED: test_empty.py (FAIL)", out)

    def test_tree_checks_licence_command_catches_untracked_unlicensed_file_and_allows_deletion(self):
        import shutil
        prod_manifest = json.loads((TESTS_DIR / "tree_checks.json").read_text(encoding="utf-8"))
        spdx_cmds = [c for c in prod_manifest["commands"] if "check-spdx.py" in " ".join(c["argv"])]
        self.assertEqual(len(spdx_cmds), 1)
        subprocess.run(["git", "init", "-q", str(self.dir)], check=True)
        (self.dir / "scripts").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / "scripts" / "check-spdx.py", self.dir / "scripts" / "check-spdx.py")
        tag = "SPDX-" + "License-Identifier:"
        self.write("scripts/ok.py", f"# {tag} GPL-3.0-or-later\n# Copyright 2026 Rizonesoft\n")
        self.write("scripts/removed.py", f"# {tag} GPL-3.0-or-later\n# Copyright 2026 Rizonesoft\n")
        subprocess.run(["git", "-C", str(self.dir), "add", "scripts/check-spdx.py", "scripts/ok.py",
                        "scripts/removed.py"], check=True)
        (self.dir / "scripts/removed.py").unlink()  # unstaged deletion must not fail
        new_tool = self.write("scripts/new_tool.py", "print('missing licence')\n")
        self.write("test_dummy.py", f"# {tag} GPL-3.0-or-later\n# Copyright 2026 Rizonesoft\n" + PASSING)
        self.write("tree_checks.json", json.dumps({
            "tests": {"test_dummy.py": "dummy"},
            "commands": spdx_cmds,
        }))

        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 1, out)
        self.assertIn("scripts/new_tool.py: no", out)
        self.assertIn(f"FAILED: {spdx_cmds[0]['name']} (FAIL)", out)

        new_tool.write_text(f"# {tag} GPL-3.0-or-later\n# Copyright 2026 Rizonesoft\nprint('ok')\n", encoding="utf-8")
        code, out = run("-s", str(self.dir), "--tree-checks")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().endswith("OK"), out)

    def test_six_skill_files_require_tree_checks_for_covered_folders(self):
        for root_dir in (REPO / ".claude" / "skills", REPO / ".agents" / "skills"):
            proc = _section_slice((root_dir / "process-todo-section" / "SKILL.md").read_text(encoding="utf-8"),
                                  "### 6. Run the Test checkpoint")
            self.assertIn("python scripts/run-tests.py --tree-checks", proc, str(root_dir))
            plan = (root_dir / "process-plan" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("python scripts/run-tests.py --tree-checks", plan, str(root_dir))
            rev = _section_slice((root_dir / "review-todo-section" / "SKILL.md").read_text(encoding="utf-8"),
                                 "### 3. Review passes")
            self.assertIn("python scripts/run-tests.py --tree-checks", rev, str(root_dir))


if __name__ == "__main__":
    unittest.main()
