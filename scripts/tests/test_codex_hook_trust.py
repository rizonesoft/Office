# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for scripts/codex-hook-trust.py AppServer process-tree containment and JSON-RPC."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from no_window import NO_WINDOW

SCRIPTS = Path(__file__).resolve().parents[1]
REPO = SCRIPTS.parent
SCRIPT = SCRIPTS / "codex-hook-trust.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("office_codex_hook_trust", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STUB_SERVER = """import json, subprocess, sys
child = None
if len(sys.argv) > 2 and sys.argv[2] == "--spawn-child":
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "hooks/list":
        result = {"data": [{"hooks": [{
            "source": "project",
            "eventName": "stop",
            "sourcePath": sys.argv[1],
            "command": "python3 scripts/codex-campaign-hook.py",
            "key": "hook-1",
            "currentHash": "abc123",
            "trustStatus": "trusted",
        }]}]}
    elif method == "child/pid":
        result = {"pid": child.pid if child else 0}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
"""


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        listed = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
        ).stdout or ""
        return f'"{pid}"' in listed
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class CodexHookTrustAppServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stub = Path(self.tmp.name) / "stub_server.py"
        self.stub.write_text(STUB_SERVER, encoding="utf-8")

    def test_check_talks_json_rpc_through_process_tree_and_closes_cleanly(self):
        hook_file = str(REPO / ".codex" / "hooks.json")
        env = {
            **os.environ,
            "CODEX_HOOK_TRUST_SERVER": json.dumps([sys.executable, "-B", str(self.stub), hook_file]),
        }
        done = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--check"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(REPO),
            env=env,
            creationflags=NO_WINDOW,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("trusted", done.stdout.lower())

    def test_close_terminates_descendant_processes(self):
        mod = _load_module()
        server = mod.AppServer([sys.executable, "-B", str(self.stub), "unused", "--spawn-child"], REPO)
        try:
            child_pid = int(server.call("child/pid", {})["pid"])
            self.assertGreater(child_pid, 0)
            self.assertTrue(_pid_alive(child_pid))
        finally:
            server.close()
        deadline = time.monotonic() + 5.0
        while _pid_alive(child_pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse(_pid_alive(child_pid), f"descendant {child_pid} survived AppServer.close()")

    def test_init_cleans_up_tree_when_reader_thread_start_fails(self):
        mod = _load_module()
        started_trees = []
        orig_tree = mod.process_tree.Tree
        real_thread = mod.threading.Thread

        def tracking_tree(*args, **kwargs):
            tree = orig_tree(*args, **kwargs)
            started_trees.append(tree)
            return tree

        class FailingReaderThread(real_thread):
            def start(self):
                if getattr(self._target, "__name__", "") == "_read":
                    raise RuntimeError("thread boom")
                return super().start()

        with mock.patch.object(mod.process_tree, "Tree", side_effect=tracking_tree), \
                mock.patch.object(mod.threading, "Thread", FailingReaderThread):
            with self.assertRaisesRegex(RuntimeError, "thread boom"):
                mod.AppServer([sys.executable, "-B", str(self.stub), "unused"], REPO)
        self.assertEqual(len(started_trees), 1)
        self.assertIsNotNone(started_trees[0].child)
        self.assertIsNotNone(started_trees[0].child.poll(), "server process survived failed AppServer.__init__")
        self.assertTrue(started_trees[0].ended)

    def test_project_key_uses_normcase_on_windows(self):
        mod = _load_module()
        sample = Path("SomeFolder") / "Sub"
        expected = os.path.normcase(str(sample)) if os.name == "nt" else str(sample)
        self.assertEqual(mod.project_key(sample), expected)


if __name__ == "__main__":
    unittest.main()
