import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from failrecall.compress import compress
from failrecall.__main__ import parse_cli
from failrecall.fixtures import make_case
from failrecall.scoring import score
from tests.live import grade

DATA = Path(__file__).resolve().parents[1] / "benchmarks" / "v0.3"
GO = b"=== RUN   TestCache\n%s--- FAIL: TestCache (0.04s)\nFAIL\n"
PROGRESS = b"".join(b"processed row %d\n" % n for n in range(40))


class Compress(unittest.TestCase):
    def test_frozen_corpus(self):
        raw = json.loads((DATA / "raw.json").read_text())
        saved = json.loads((DATA / "failrecall.json").read_text())
        self.assertEqual(len(raw), 12)
        for case, log in raw.items():
            with self.subTest(case=case):
                data = log.encode()
                shorter = compress(data)
                self.assertEqual(shorter, saved[case].encode())
                self.assertLess(len(shorter), len(data))
                expected = make_case(*case.split("/")).expected
                self.assertTrue(score(case, data, shorter, expected).passed)

    def test_passthrough(self):
        for data in (b"", b"plain\r\n", PROGRESS, GO % b"\x00", GO % b"\xff",
                     b"TAP version 13\nok 1 - valid\n", b"FATAL disk full\n"):
            self.assertEqual(compress(data), data)

    def test_counter(self):
        raw = GO % (PROGRESS + b"connection reset\n" + PROGRESS)
        result = compress(raw)
        self.assertIn(b"processed row 0\n", result)
        self.assertIn(b"processed row 39\n", result)
        self.assertEqual(result.count(b"38 sequential lines omitted"), 2)
        self.assertIn(b"connection reset", result)
        self.assertIn(b"FAIL TestCache", result)

    def test_preserve_text(self):
        raw = GO % PROGRESS
        self.assertEqual(compress(raw, ["unrelated", "processed row 19"]), raw)
        self.assertEqual(compress(raw, ["TestCache"]), raw)
        self.assertNotEqual(compress(raw, ["absent"]), raw)
        with self.assertRaises(ValueError):
            compress(raw, [" "])

    def test_unexpected_counters_and_gaps(self):
        for label in (b"failed shard", b"processed error", b"HTTP code", b"order id"):
            data = PROGRESS.replace(b"processed row", label)
            self.assertIn(data, compress(GO % data))
        gap = PROGRESS.replace(b"processed row 10\n", b"processed row 502\n")
        self.assertIn(b"processed row 502", compress(GO % gap))

    def test_parallel_go(self):
        raw = (b"=== RUN   TestAuth\n=== PAUSE TestAuth\n=== RUN   TestOther\n"
               b"=== CONT  TestAuth\npanic: denied\ntrace.go:33\n"
               b"--- FAIL: TestAuth (0.00s)\n--- FAIL: TestOther (0.00s)\nFAIL\n")
        result = compress(raw)
        for marker in (b"FAIL TestAuth", b"FAIL TestOther", b"panic: denied", b"trace.go:33"):
            self.assertIn(marker, result)

    def test_tap_expected_actual_and_external_frames(self):
        raw = (b"TAP version 13\n# Subtest: compare\nnot ok 1 - compare\n"
               b"  expected: 12\n  actual: 13\n  error: |-\n    failure\n"
               b"    fake (node:internal/util:2:3)\n  stack: |-\n"
               b"    read (file.js:2:4)\n    run (node:internal/test_runner/test:33:1)\n")
        result = compress(raw)
        for marker in (b"not ok 1 - compare", b"expected: 12", b"actual: 13", b"file.js:2:4",
                       b"failure", b"fake (node:internal/util:2:3)"):
            self.assertIn(marker, result)
        self.assertNotIn(b"run (node:internal", result)

    def test_pytest_parameter_and_captured_stderr(self):
        raw = (b"==== FAILURES ====\r\n___ test_path[us] ___\r\n"
               b"E   \x1b[31mPermissionError: blocked\x1b[0m\r\n"
               b"--- Captured stderr call ---\r\nquota exceeded\r\n"
               b"==== short test summary info ====\r\nFAILED f.py::test_path[us] - blocked\r\n")
        result = compress(raw)
        for marker in (b"test_path[us]", b"PermissionError: blocked", b"quota exceeded",
                       b"FAILED f.py::test_path[us]"):
            self.assertIn(marker, result)

    def test_live_grade_cannot_credit_guesses_as_visible(self):
        row = grade({"go/stderr": "TestUpload\nupload rejected"},
                    "01|TestUpload upload rejected storage quota exceeded")
        self.assertEqual(row["expected_but_not_visible"], 1)
        with self.assertRaises(ValueError):
            grade({"go/stderr": "TestUpload"}, "No answer")


class Command(unittest.TestCase):
    def test_nested_separator(self):
        args = parse_cli(["bench", "--tokens", "--wrapper", "failrecall", "run", "--"])
        self.assertEqual(args.wrapper, ["failrecall", "run", "--"])
        self.assertEqual(args.tokens, "o200k_base")

    def cli(self, *args, data=b""):
        return subprocess.run([sys.executable, "-m", "failrecall", *args], input=data,
                              capture_output=True, timeout=20)

    def test_stdin_and_file(self):
        raw = GO % PROGRESS
        self.assertEqual(self.cli("compress", data=raw).stdout, compress(raw))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "with spaces.txt"
            path.write_bytes(raw)
            result = self.cli("compress", str(path), "--keep", "processed row 16")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, raw)

    def test_wrapper(self):
        code = ("import sys;print('=== RUN   TestCache',flush=True);"
                "print(sys.argv[1],file=sys.stderr);print('--- FAIL: TestCache (0.05s)');"
                "sys.exit(7)")
        result = self.cli("run", "--", sys.executable, "-c", code, "limit & retry")
        self.assertEqual(result.returncode, 7)
        self.assertIn(b"limit & retry", result.stdout)
        self.assertIn(b"FAIL TestCache", result.stdout)
        self.assertEqual(self.cli("run", "--", sys.executable, "-c", "pass").returncode, 0)

    def test_input_errors(self):
        for args in (("run", "--"), ("run", "--", "nonexistent-failrecall-bin"),
                     ("compress", "--keep", ""), ("compress", "no-such-failrecall-log")):
            result = self.cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"failrecall:", result.stderr)
