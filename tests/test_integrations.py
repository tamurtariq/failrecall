import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from failrecall.compress import compress
from failrecall.integration import FILES, hook, integrate, rewrite


class AgentHooks(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"FAILRECALL_DISABLE": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.event = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                      "tool_input": {"command": "go test -v ./...", "timeout": 30}}

    def test_rewrites(self):
        for cmd in ("pytest", "python -m pytest -q", "python3 -m pytest tests/a.py::test_x",
                    "go test ./...", "node --test", "node --test --test-reporter=tap a.test.js"):
            self.assertEqual(rewrite(cmd), "failrecall run -- " + cmd)

    def test_skip(self):
        for cmd in ("go build", "npm test", "foo pytest", "pytestx", "go testx", None, "",
                    "pytest && echo x", "pytest > out", "pytest -k 'cond'", "pytest a*.py",
                    "pytest $target", "pytest $(echo x)", "pytest | head", "pytest;pwd",
                    "pytest\ncmd", "node --test --watch", "go test -json ./...",
                    "node --test --test-reporter=spec", "pytest --pdb", "go test -c",
                    "go test -exec=echo ./...", "go test -toolexec echo", "go test -args -cmd",
                    "failrecall run -- pytest", "rtk go test", "python -m unittest"):
            self.assertIsNone(rewrite(cmd), cmd)

    def test_contract(self):
        for agent in ("claude", "codex"):
            reply = hook(agent, self.event)["hookSpecificOutput"]
            self.assertEqual(reply["hookEventName"], "PreToolUse")
            self.assertEqual(reply["updatedInput"], {"command": "failrecall run -- go test -v ./...",
                                                     "timeout": 30})
            self.assertEqual(reply.get("permissionDecision"), "allow" if agent == "codex" else None)
            self.assertEqual(hook(agent, dict(self.event, tool_input=reply["updatedInput"])), {})
        self.assertEqual(hook("opencode", self.event), {"command": "failrecall run -- go test -v ./..."})

    def test_ignore(self):
        for changed in (None, [], {}, dict(self.event, tool_name="Read"),
                        dict(self.event, hook_event_name="PermissionRequest"),
                        dict(self.event, tool_input=1), dict(self.event, tool_input={
                            "command": "pytest", "run_in_background": True})):
            self.assertEqual(hook("codex", changed), {})
        os.environ["FAILRECALL_DISABLE"] = "1"
        self.assertEqual(hook("claude", self.event), {})


class ProjectSettings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_cycle(self):
        for agent, name in FILES.items():
            path = self.root / name
            self.assertEqual(integrate(self.root, agent, "status"), "absent")
            self.assertFalse(path.exists())
            self.assertEqual(integrate(self.root, agent, "install"), "configured")
            first = path.read_bytes()
            self.assertEqual(integrate(self.root, agent, "install"), "already configured")
            self.assertEqual(path.read_bytes(), first)
            self.assertEqual(integrate(self.root, agent, "status"), "configured")
            self.assertEqual(integrate(self.root, agent, "remove"), "removed")
            self.assertEqual(integrate(self.root, agent, "remove"), "absent")
            self.assertFalse(path.exists())

    def test_preserve_user_configuration(self):
        original = {"hooks": {"Stop": [], "PreToolUse": [{"matcher": "Read", "hooks": []}]},
                    "permissions": {"deny": ["Read(.env)"]}}
        for agent in ("claude", "codex"):
            path = self.root / FILES[agent]
            path.parent.mkdir()
            path.write_text(json.dumps(original))
            integrate(self.root, agent, "install")
            updated = json.loads(path.read_text())
            self.assertEqual(len(updated["hooks"]["PreToolUse"]), 2)
            integrate(self.root, agent, "remove")
            self.assertEqual(json.loads(path.read_text()), original)

    def test_refuse_conflicts(self):
        for agent in FILES:
            path = self.root / FILES[agent]
            path.parent.mkdir(parents=True)
            for content in ('my local plugin', '{"hooks":1}', '{"a":1,"a":2}'):
                path.write_text(content)
                for action in ("install", "remove"):
                    with self.assertRaises(ValueError):
                        integrate(self.root, agent, action)
                    self.assertEqual(path.read_text(), content)

    def test_no_link_writes(self):
        dest = self.root / "other"
        dest.mkdir()
        try:
            (self.root / ".claude").symlink_to(dest, target_is_directory=True)
        except OSError:
            self.skipTest("host does not permit test symlinks")
        with self.assertRaises(ValueError):
            integrate(self.root, "claude", "install")
        self.assertFalse(list(dest.iterdir()))


class RealFormats(unittest.TestCase):
    def test_nested_tap(self):
        raw = (b"TAP version 13\n# Subtest: group\n    # Subtest: good\n    ok 1 - good\n"
               b"      ---\n      duration_ms: 0.999\n      type: 'test'\n      ...\n"
               b"    # Subtest: mismatch\n    not ok 2 - mismatch\n      ---\n"
               b"      error: 'not equal'\n      actual: 'x'\n      expected: 'y'\n"
               b"      stack: |-\n        check (file.js:2:7)\n"
               b"        async f (node:internal/test_runner/test:11:3)\n      ...\n"
               b"not ok 1 - group\n# pass 1\n# fail 2\n")
        out = compress(raw)
        self.assertNotIn(b"node:internal", out)
        self.assertNotIn(b"ok 1 - good", out)
        for marker in (b"not ok 2 - mismatch", b"not equal", b"actual: 'x'", b"expected: 'y'",
                       b"file.js:2:7", b"not ok 1 - group", b"# pass 1"):
            self.assertIn(marker, out)
        self.assertEqual(compress(raw, ["ok 1 - good"]), raw)

    def test_go_elide_only_adjacent_silent_pass(self):
        raw = (b"=== RUN   TestA\n--- PASS: TestA (0.00s)\n"
               b"=== RUN   TestB\nwarning: low disk\n--- PASS: TestB (0.00s)\n"
               b"=== RUN   TestC\nbad state\n--- FAIL: TestC (0.00s)\nFAIL\n")
        out = compress(raw)
        self.assertNotIn(b"TestA", out)
        self.assertIn(b"warning: low disk", out)
        self.assertIn(b"TestB", out)
        self.assertIn(b"FAIL TestC", out)
        self.assertEqual(compress(raw, ["TestA"]), raw)
