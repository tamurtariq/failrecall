import os
import subprocess
import sys
import unittest

from failrecall.compress import compress
from failrecall.integration import rewrite
from tests.repair import patch_source


class Adaptive(unittest.TestCase):
    def test_runners(self):
        for start, end, passing in [
            ("FAIL stock.test.js", "Tests: 1 failed, 2 passed, 3 total", "PASS other.test.js"),
            (" FAIL stock.test.js > stale", " Tests 1 failed | 1 passed", " ✓ stock > ok 11ms"),
            ("test stock ... FAILED", "test result: FAILED. 1 failed", "test stock2 ... ok"),
            ("[INFO] BUILD FAILURE", "[ERROR] Tests run: 2, Failures: 1, Errors: 0",
             "[INFO] Running com.example.StockTest"),
        ]:
            log = f"{start}\n{passing}\nwrong value\ntrace.js:10:3\n{end}\n".encode()
            out = compress(log)
            self.assertEqual(out, log.replace((passing + "\n").encode(), b""))
            self.assertEqual(compress(log, [passing]), log)
            self.assertEqual(compress(log.split(end.encode())[0]), log.split(end.encode())[0])

    def test_references(self):
        frame = b"  at check (src/path/with/a/long/name.js:52:7)\n"
        log = b"FAIL stock.test.js\n" + (b"Error: stale\n" + frame)*4 + b"Tests: 1 failed, 1 total\n"
        self.assertEqual(compress(log), log)
        compact = compress(log, mode="compact")
        self.assertEqual(compact.count(b"[frame 1]"), 4)
        self.assertEqual(compact.count(b"Error: stale"), 4)
        self.assertEqual(compact.count(b"name.js:52"), 1)
        self.assertEqual(compress(log, ["name.js"], "compact"), log)
        self.assertEqual(compress(compact, mode="compact"), compact)
        big = log + b"context\n"*550
        self.assertEqual(compress(big, mode="standard"), big)
        self.assertIn(b"[frame 1]", compress(big))
        self.assertEqual(compress(b"[frame 1]\n" + big), b"[frame 1]\n" + big)
        self.assertEqual(compress(log.replace(b"52:7", b"52:9", 2), mode="compact"),
                         log.replace(b"52:7", b"52:9", 2))
        with self.assertRaises(ValueError):
            compress(log, mode="bad")
        result = subprocess.run([sys.executable, "-m", "failrecall", "compress",
                                 "--mode", "compact"], input=log, capture_output=True, check=True)
        self.assertEqual(result.stdout, compact)

    def test_new_hooks(self):
        for cmd in ("cargo test", "cargo test --lib", "cargo test --workspace"):
            self.assertEqual(rewrite(cmd), "failrecall run -- " + cmd)
        for cmd in ("mvn test", "jest --runInBand", "vitest run"):
            expected = None if os.name == "nt" else "failrecall run -- " + cmd
            self.assertEqual(rewrite(cmd), expected)
        for cmd in ("cargo run", "cargo test --message-format=json", "cargo test -- --list",
                    "vitest", "vitest run --ui", "mvn package", "mvn test deploy",
                    "jest --watchAll", "jest --json"):
            self.assertIsNone(rewrite(cmd))

    def test_no_arbitrary_edits(self):
        for name in ("bucket", "plugin"):
            self.assertIsNone(patch_source(name, "", "arbitrary code"))
