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
REPO_ANCHORS = {"REPO", "ROOT", "SCRIPTS", "TESTS"}
REPO_FOLDERS = {"scripts", ".conclave", ".claude", ".agents", "docs/reviews", "reviews", "automations", "skills", "agents"}
TEMP_CALLS = {"TemporaryDirectory", "mkdtemp", "gettempdir"}


def _path_root(node):
    """Unwrap chained path operations (`/`, method calls like `.resolve()`, `Path(...)`, `str(...)`) to the base."""
    import ast
    cur = node
    for _ in range(32):
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
            cur = cur.left
        elif isinstance(cur, ast.Call):
            if isinstance(cur.func, ast.Attribute):
                cur = cur.func.value
            elif isinstance(cur.func, ast.Name) and cur.func.id in {"Path", "PurePath", "PurePosixPath", "str"} and cur.args:
                cur = cur.args[0]
            else:
                break
        else:
            break
    return cur


def _expr_is_temp(node, temp_vars, temp_attrs, repo_vars, repo_attrs):
    """True only when `node`'s root is explicitly derived from a temp-dir helper in the current scope."""
    import ast
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            func = sub.func
            if isinstance(func, ast.Name) and func.id in TEMP_CALLS:
                return True
            if isinstance(func, ast.Attribute) and func.attr in TEMP_CALLS:
                return True
    root = _path_root(node)
    if isinstance(root, ast.Name):
        if root.id in repo_vars:
            return False
        return root.id in temp_vars
    if isinstance(root, ast.Attribute):
        if isinstance(root.value, ast.Name) and root.value.id in {"self", "cls"}:
            if root.attr in repo_attrs:
                return False
            return root.attr in temp_attrs
        if isinstance(root.value, ast.Name) and root.value.id in temp_vars and root.value.id not in repo_vars:
            return True
        if root.attr == "name" and _expr_is_temp(root.value, temp_vars, temp_attrs, repo_vars, repo_attrs):
            return True
    return False


def _expr_touches_repo(node, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs=()):
    """True when `node` references a repository root/folder anchor, `__file__`, repo-returning helper, or tracked repo binding."""
    import ast
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return any(_expr_touches_repo(elt, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs) for elt in node.elts)
    if _expr_is_temp(node, temp_vars, temp_attrs, repo_vars, repo_attrs):
        return False
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and (sub.id in repo_vars or sub.id == "__file__"):
            return True
        if isinstance(sub, ast.Call):
            fn = sub.func
            if isinstance(fn, ast.Name) and fn.id in repo_funcs:
                return True
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in {"self", "cls"} and fn.attr in repo_funcs:
                return True
        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in {"self", "cls"}:
            if sub.attr in repo_attrs:
                return True
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            val = sub.value.replace("\\", "/")
            if any(val == f or val.startswith(f + "/") or ("/" + f) in val for f in REPO_FOLDERS):
                return True
    return False


def _expr_uses_names(node, names):
    import ast
    return any(isinstance(sub, ast.Name) and sub.id in names for sub in ast.walk(node))


def _scan_call_targets(call, os_names, glob_mod_names, walk_names, glob_fn_names):
    """Return the list of path-argument AST nodes if `call` is a glob/rglob/iglob/walk invocation, else None."""
    import ast
    func = call.func
    all_args = [*call.args, *(kw.value for kw in call.keywords)]
    if isinstance(func, ast.Attribute) and func.attr in {"glob", "rglob"}:
        if isinstance(func.value, ast.Name) and func.value.id in glob_mod_names:
            return all_args
        return [func.value]
    if isinstance(func, ast.Attribute) and func.attr == "iglob" and isinstance(func.value, ast.Name) and func.value.id in glob_mod_names:
        return all_args
    if isinstance(func, ast.Attribute) and func.attr == "walk" and isinstance(func.value, ast.Name) and func.value.id in os_names:
        return all_args
    if isinstance(func, ast.Name) and func.id in (walk_names | glob_fn_names):
        return all_args
    return None


def _propagate_stmts(stmts, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs, allow_self_attrs=False):
    """Propagate temp and repo bindings through a statement list without recursing into nested FunctionDef/ClassDef."""
    import ast
    def walk_body(nodes):
        for stmt in nodes:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            yield stmt
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.stmt):
                    yield from walk_body([child])

    flat = list(walk_body(stmts))
    for _ in range(5):
        before = (len(repo_vars), len(repo_attrs), len(temp_vars), len(temp_attrs))
        for stmt in flat:
            if isinstance(stmt, ast.With):
                for item in stmt.items:
                    if _expr_is_temp(item.context_expr, temp_vars, temp_attrs, repo_vars, repo_attrs):
                        if isinstance(item.optional_vars, ast.Name):
                            temp_vars.add(item.optional_vars.id)
                            repo_vars.discard(item.optional_vars.id)
            elif isinstance(stmt, ast.Assign):
                is_temp = _expr_is_temp(stmt.value, temp_vars, temp_attrs, repo_vars, repo_attrs)
                is_repo = (not is_temp) and _expr_touches_repo(stmt.value, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs)
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        if is_temp:
                            temp_vars.add(target.id)
                            repo_vars.discard(target.id)
                        elif is_repo:
                            repo_vars.add(target.id)
                            temp_vars.discard(target.id)
                    elif allow_self_attrs and isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in {"self", "cls"}:
                        if is_temp:
                            temp_attrs.add(target.attr)
                            repo_attrs.discard(target.attr)
                        elif is_repo:
                            repo_attrs.add(target.attr)
                            temp_attrs.discard(target.attr)
            elif isinstance(stmt, ast.For):
                is_temp = _expr_is_temp(stmt.iter, temp_vars, temp_attrs, repo_vars, repo_attrs)
                is_repo = (not is_temp) and _expr_touches_repo(stmt.iter, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs)
                if isinstance(stmt.target, ast.Name):
                    if is_temp:
                        temp_vars.add(stmt.target.id)
                        repo_vars.discard(stmt.target.id)
                    elif is_repo:
                        repo_vars.add(stmt.target.id)
                        temp_vars.discard(stmt.target.id)
        if (len(repo_vars), len(repo_attrs), len(temp_vars), len(temp_attrs)) == before:
            break
    return flat


def _calls_in_stmts(stmts):
    import ast
    calls = []
    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Call):
            calls.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)
    for stmt in stmts:
        visit(stmt)
    return calls


def _returns_in_stmts(stmts):
    import ast
    rets = []
    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Return) and node.value is not None:
            rets.append(node.value)
        for child in ast.iter_child_nodes(node):
            visit(child)
    for stmt in stmts:
        visit(stmt)
    return rets


def _func_params(fn, strip_self=False):
    """Return (positional_names, kw_names, vararg_name, kwarg_name, default_pairs) for any Python FunctionDef."""
    pos = [a.arg for a in (*fn.args.posonlyargs, *fn.args.args)]
    if strip_self and pos and pos[0] in {"self", "cls"}:
        pos = pos[1:]
    kw_only = [a.arg for a in fn.args.kwonlyargs]
    all_names = list(dict.fromkeys([*pos, *kw_only]))
    vararg = fn.args.vararg.arg if fn.args.vararg else None
    kwarg = fn.args.kwarg.arg if fn.args.kwarg else None
    if vararg:
        all_names.append(vararg)
    if kwarg:
        all_names.append(kwarg)
    pos_all = [*fn.args.posonlyargs, *fn.args.args]
    defs = fn.args.defaults
    default_pairs = [(a.arg, d) for a, d in zip(pos_all[len(pos_all) - len(defs):], defs)]
    for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
        if d is not None:
            default_pairs.append((a.arg, d))
    return pos, kw_only, vararg, kwarg, all_names, default_pairs


def _nested_funcs(stmts):
    """Yield direct nested FunctionDef/AsyncFunctionDef nodes inside `stmts` (not descending into their bodies)."""
    import ast
    def visit(nodes):
        for stmt in nodes:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield stmt
                continue
            if isinstance(stmt, ast.ClassDef):
                continue
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.stmt):
                    yield from visit([child])
    yield from visit(stmts)


def _file_scans_repo(tree):
    """Scope-aware interprocedural AST check: True when `tree` globs or walks a repository folder."""
    import ast
    os_names = {"os"}
    glob_mod_names = {"glob"}
    walk_names = set()
    glob_fn_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    os_names.add(alias.asname or alias.name)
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

    # Collect all functions (top-level, methods, and nested) for interprocedural call-arg & return tracking.
    top_funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]

    class_names = {cls.name for cls in classes}
    class_bases = {}
    for cls in classes:
        bases = []
        for b in cls.bases:
            if isinstance(b, ast.Name):
                bases.append(b.id)
            elif isinstance(b, ast.Attribute):
                bases.append(b.attr)
        class_bases[cls.name] = bases

    def class_mro(name, stack=()):
        """Compute Python C3 linearization for local classes (cycle-safe)."""
        if not name or name in stack:
            return []
        bases = [b for b in class_bases.get(name, ()) if b in class_names]
        if not bases:
            return [name]
        seqs = [s for s in ([class_mro(b, (*stack, name)) for b in bases] + [list(bases)]) if s]
        result = [name]
        while seqs:
            head = None
            for s in seqs:
                cand = s[0]
                if not any(cand in other[1:] for other in seqs):
                    head = cand
                    break
            if head is None:
                for s in seqs:
                    for item in s:
                        if item not in result:
                            result.append(item)
                return result
            result.append(head)
            for s in seqs:
                if s[0] == head:
                    s.pop(0)
            seqs = [s for s in seqs if s]
        return result

    def resolve_callee(name, scope_key, table):
        """Resolve a bare function name using Python LEGB (skipping class scopes), never colliding across sibling scopes."""
        prefix = scope_key
        while prefix:
            if prefix not in class_names:
                cand = f"{prefix}.{name}"
                if cand in table:
                    return cand
            prefix = prefix.rpartition(".")[0]
        return name if name in table else None

    def resolve_attr_callee(call_func, cls_name, table):
        """Resolve `self.m`, `cls.m`, `super().m`, `ClassName.m`, or `ClassName().m` across local C3 MRO."""
        if not isinstance(call_func, ast.Attribute):
            return None
        attr = call_func.attr
        val = call_func.value
        start_cls = None
        skip_self = False
        if isinstance(val, ast.Name):
            if val.id in {"self", "cls"}:
                start_cls = cls_name
            elif val.id in class_names:
                start_cls = val.id
        elif isinstance(val, ast.Call):
            if isinstance(val.func, ast.Name):
                if val.func.id == "super":
                    start_cls = cls_name
                    skip_self = True
                elif val.func.id in class_names:
                    start_cls = val.func.id
        if not start_cls:
            return None
        mro = class_mro(start_cls)
        if skip_self:
            mro = mro[1:]
        for cname in mro:
            cand = f"{cname}.{attr}"
            if cand in table:
                return cand
        return None

    all_funcs = {}
    def register_func(fn, key, strip_self=False):
        pos, kw_only, vararg, kwarg, all_names, _ = _func_params(fn, strip_self=strip_self)
        all_funcs[key] = (pos, kw_only, vararg, kwarg, all_names, fn)
        for sub in _nested_funcs(fn.body):
            register_func(sub, f"{key}.{sub.name}", strip_self=False)

    for fn in top_funcs:
        register_func(fn, fn.name, strip_self=False)
    for cls in classes:
        for item in cls.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                register_func(item, f"{cls.name}.{item.name}", strip_self=True)

    # Determine which function parameters (positional, keyword-only, *args, **kwargs) flow into a glob/walk call.
    walks_params = {key: set() for key in all_funcs}
    for _ in range(4):
        changed = False
        for key, (pos, kw_only, vararg, kwarg, all_names, fn) in all_funcs.items():
            if not all_names:
                continue
            param_pos = {name: idx for idx, name in enumerate(pos)}
            taint = {name: {name} for name in all_names}
            for stmt in fn.body:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Assign):
                        for p, aliases in taint.items():
                            if _expr_uses_names(sub.value, aliases):
                                for t in sub.targets:
                                    if isinstance(t, ast.Name):
                                        aliases.add(t.id)

            def mark_param(p):
                nonlocal changed
                before = len(walks_params[key])
                walks_params[key].add(p)
                if p in param_pos:
                    walks_params[key].add(param_pos[p])
                if p == vararg:
                    walks_params[key].add("*")
                if p == kwarg:
                    walks_params[key].add("**")
                if len(walks_params[key]) != before:
                    changed = True

            cls_prefix = key.partition(".")[0] if ("." in key and key.partition(".")[0] in class_names) else None
            for call in _calls_in_stmts(fn.body):
                targets = _scan_call_targets(call, os_names, glob_mod_names, walk_names, glob_fn_names)
                if targets is not None:
                    for p, aliases in taint.items():
                        if any(_expr_uses_names(arg, aliases) for arg in targets):
                            mark_param(p)
                callee_name = None
                if isinstance(call.func, ast.Name):
                    callee_name = resolve_callee(call.func.id, key, walks_params)
                elif isinstance(call.func, ast.Attribute):
                    callee_name = resolve_attr_callee(call.func, cls_prefix, walks_params)
                if callee_name and walks_params[callee_name]:
                    c_walked = walks_params[callee_name]
                    for idx, arg in enumerate(call.args):
                        if idx in c_walked or "*" in c_walked:
                            for p, aliases in taint.items():
                                if _expr_uses_names(arg, aliases):
                                    mark_param(p)
                    for kw in call.keywords:
                        if (kw.arg in c_walked) or ("**" in c_walked) or (kw.arg is None and c_walked):
                            for p, aliases in taint.items():
                                if _expr_uses_names(kw.value, aliases):
                                    mark_param(p)
        if not changed:
            break

    # Module-level bindings and repo-returning helpers.
    mod_repo = set(REPO_ANCHORS)
    mod_temp = set()
    repo_funcs = set()
    for _ in range(3):
        _propagate_stmts(tree.body, mod_repo, set(), mod_temp, set(), repo_funcs, allow_self_attrs=False)
        for fn in top_funcs:
            lr, lt = set(mod_repo), set(mod_temp)
            _, _, _, _, _, default_pairs = _func_params(fn)
            for a, d in default_pairs:
                if _expr_touches_repo(d, mod_repo, set(), mod_temp, set(), repo_funcs):
                    lr.add(a)
            _propagate_stmts(fn.body, lr, set(), lt, set(), repo_funcs, allow_self_attrs=False)
            if any(_expr_touches_repo(rv, lr, set(), lt, set(), repo_funcs) for rv in _returns_in_stmts(fn.body)):
                repo_funcs.add(fn.name)

    def _is_scan_callable(expr, scope_key, cls_name):
        if isinstance(expr, ast.Name):
            if expr.id in (walk_names | glob_fn_names):
                return True
            ck = resolve_callee(expr.id, scope_key, walks_params)
            return bool(ck and walks_params[ck])
        if isinstance(expr, ast.Attribute):
            if expr.attr == "walk" and isinstance(expr.value, ast.Name) and expr.value.id in os_names:
                return True
            if expr.attr in {"glob", "iglob"} and isinstance(expr.value, ast.Name) and expr.value.id in glob_mod_names:
                return True
            ck = resolve_attr_callee(expr, cls_name, walks_params)
            return bool(ck and walks_params[ck])
        return False

    def scope_calls_scan(stmts, repo_vars, repo_attrs, temp_vars, temp_attrs, cls_name=None, scope_key=""):
        for call in _calls_in_stmts(stmts):
            targets = _scan_call_targets(call, os_names, glob_mod_names, walk_names, glob_fn_names)
            if targets is not None:
                if any(_expr_touches_repo(arg, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs) for arg in targets):
                    return True
            # Higher-order calls like `map(os.walk, [REPO / 'scripts'])` or `partial(walk, REPO / 'scripts')`.
            if isinstance(call.func, ast.Name) and call.func.id in {"map", "partial"} and len(call.args) >= 2:
                if _is_scan_callable(call.args[0], scope_key, cls_name):
                    rest = [*call.args[1:], *(kw.value for kw in call.keywords)]
                    if any(_expr_touches_repo(arg, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs) for arg in rest):
                        return True
            callee_key = None
            if isinstance(call.func, ast.Name):
                callee_key = resolve_callee(call.func.id, scope_key, walks_params)
            elif isinstance(call.func, ast.Attribute):
                callee_key = resolve_attr_callee(call.func, cls_name, walks_params)
            if callee_key and walks_params[callee_key]:
                c_walked = walks_params[callee_key]
                for idx, arg in enumerate(call.args):
                    if (idx in c_walked or "*" in c_walked) and _expr_touches_repo(arg, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs):
                        return True
                for kw in call.keywords:
                    if ((kw.arg in c_walked) or ("**" in c_walked) or (kw.arg is None and c_walked)) and _expr_touches_repo(kw.value, repo_vars, repo_attrs, temp_vars, temp_attrs, repo_funcs):
                        return True
        return False

    def check_func_tree(fn, parent_repo, repo_attrs, parent_temp, temp_attrs, scope_key, allow_self_attrs=False, cls_name=None):
        lr, lt = set(parent_repo), set(parent_temp)
        _, _, _, _, _, default_pairs = _func_params(fn, strip_self=allow_self_attrs)
        for a, d in default_pairs:
            if _expr_touches_repo(d, parent_repo, repo_attrs, parent_temp, temp_attrs, repo_funcs):
                lr.add(a)
        _propagate_stmts(fn.body, lr, repo_attrs, lt, temp_attrs, repo_funcs, allow_self_attrs=allow_self_attrs)
        if scope_calls_scan(fn.body, lr, repo_attrs, lt, temp_attrs, cls_name=cls_name, scope_key=scope_key):
            return True
        for sub in _nested_funcs(fn.body):
            if check_func_tree(sub, lr, repo_attrs, lt, temp_attrs, f"{scope_key}.{sub.name}", allow_self_attrs=allow_self_attrs, cls_name=cls_name):
                return True
        return False

    # 1. Check module-level code.
    if scope_calls_scan(tree.body, mod_repo, set(), mod_temp, set(), scope_key=""):
        return True

    # 2. Check each top-level function (and any nested functions) in its own scope.
    for fn in top_funcs:
        if check_func_tree(fn, mod_repo, set(), mod_temp, set(), fn.name, allow_self_attrs=False):
            return True

    # 3. Collect per-class attributes (then inherit along local MRO) and check each class's methods.
    cls_attrs = {cls.name: (set(), set()) for cls in classes}
    for cls in classes:
        r_attrs, t_attrs = cls_attrs[cls.name]
        for stmt in cls.body:
            if isinstance(stmt, ast.Assign):
                is_temp = _expr_is_temp(stmt.value, mod_temp, set(), mod_repo, set())
                is_repo = (not is_temp) and _expr_touches_repo(stmt.value, mod_repo, set(), mod_temp, set(), repo_funcs)
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        if is_temp:
                            t_attrs.add(target.id)
                        elif is_repo:
                            r_attrs.add(target.id)
        methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for _ in range(2):
            for fn in methods:
                lr, lt = set(mod_repo), set(mod_temp)
                _, _, _, _, _, default_pairs = _func_params(fn, strip_self=True)
                for a, d in default_pairs:
                    if _expr_touches_repo(d, mod_repo, r_attrs, mod_temp, t_attrs, repo_funcs):
                        lr.add(a)
                _propagate_stmts(fn.body, lr, r_attrs, lt, t_attrs, repo_funcs, allow_self_attrs=True)
                if any(_expr_touches_repo(rv, lr, r_attrs, lt, t_attrs, repo_funcs) for rv in _returns_in_stmts(fn.body)):
                    repo_funcs.add(fn.name)
    for cls in classes:
        merged_r, merged_t = set(), set()
        for cname in reversed(class_mro(cls.name)):
            br, bt = cls_attrs.get(cname, (set(), set()))
            merged_r |= br
            merged_r -= bt
            merged_t |= bt
            merged_t -= br
        methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for fn in methods:
            if check_func_tree(fn, mod_repo, merged_r, mod_temp, merged_t, f"{cls.name}.{fn.name}", allow_self_attrs=True, cls_name=cls.name):
                return True
    return False


def scanning_tests(folder=TESTS_DIR):
    """Test filenames in `folder` that glob or walk repository tool, skill, agent or review folders (AST-based)."""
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
                "test_walk_class_method_does_not_shadow_module_helper.py",
                "test_walk_class_repo_attr.py",
                "test_walk_diamond_mro.py",
                "test_walk_fstring.py",
                "test_walk_helper_arg.py",
                "test_walk_helper_repo.py",
                "test_walk_import.py",
                "test_walk_inherited_mixin_helper.py",
                "test_walk_kwarg.py",
                "test_walk_kwonly_helper.py",
                "test_walk_nested_fn.py",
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
