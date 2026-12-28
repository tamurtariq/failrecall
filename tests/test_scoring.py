import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile

from failrecall.__main__ import main
from failrecall.bench import bench
from failrecall.scoring import Evidence, score, summarize


class Scoring(unittest.TestCase):
    expected = Evidence(("TestRead", "TestWrite"), ("wrong count",))
    raw = b"TestRead\nTestWrite\nwrong count\n"

    def check(self, candidate, *codes):
        return score("case", self.raw, candidate, self.expected, *codes)

    def test_removed_failure(self):
        result = self.check(b"TestReadLong\nTestWrite\nwrong count\n")
        self.assertEqual(result.lost_tests, ["TestRead"])
        self.assertFalse(result.passed)

    def test_evidence_on_different_lines(self):
        result = self.check(b"TestRead TestWrite\nok\n")
        self.assertEqual(result.lost_diagnostics, ["wrong count"])
        self.assertFalse(result.passed)

    def test_false_green_even_if_all_text_survives(self):
        result = self.check(self.raw, 1, 0)
        self.assertFalse(result.passed)
        self.assertEqual(summarize([result])["exit_mismatches"], 1)

    def test_changed_nonzero_code(self):
        self.assertFalse(self.check(self.raw, 2, 1).passed)

    def test_no_exit_comparison(self):
        self.assertEqual(summarize([self.check(self.raw)])["exit_codes_compared"], 0)

    def test_invalid_controls(self):
        for data in (Evidence((), ()), Evidence(("TestRead", "TestRead"), ()),
                     Evidence((" ",), ()), Evidence(("Unknown",), ())):
            with self.subTest(data=data), self.assertRaises(ValueError):
                score("bad", self.raw, self.raw, data)
        with self.assertRaises(ValueError):
            self.check(self.raw, 1)

    def test_color_and_crlf(self):
        self.assertTrue(self.check(b"\033[31mTestRead\033[0m\r\nTestWrite wrong count", 1, 1).passed)

    def test_literals(self):
        result = score("param", b"x[1] x[12]", b"x[12]", Evidence(("x[1]",), ()))
        self.assertFalse(result.passed)

    def test_totals(self):
        s = summarize([self.check(self.raw), self.check(b"")])
        self.assertEqual((s["passed"], s["tests_kept"], s["tests_total"]), (1, 2, 4))
        self.assertEqual((s["diagnostics_kept"], s["diagnostics_total"]), (1, 2))

    def test_saved_logs(self):
        with tempfile.TemporaryDirectory() as root:
            a, b = Path(root, "raw"), Path(root, "filtered")
            a.write_bytes(self.raw + b"private-value")
            b.write_bytes(b"TestRead")
            args = ["compare", str(a), str(b), "--json", "--test", "TestRead"]
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(args), 0)
            self.assertNotIn("private-value", out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["summary"]["passed"], 1)
            with redirect_stdout(StringIO()):
                self.assertEqual(main(args + ["--test", "TestWrite"]), 1)
                self.assertEqual(main(args + ["--diagnostic", "missing"]), 2)

    def test_invalid_cli_inputs(self):
        for flags in (["--filter"], ["--wrapper"], ["--tail", "0"]):
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["bench", "--json", *flags]), 2)


class LiveFilters(unittest.TestCase):
    def test_passthrough(self):
        rows = bench(["node"], reader=[sys.executable, "-c",
                     "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"])
        self.assertEqual(summarize(rows)["passed"], 4)
        self.assertTrue(all(r.raw_exit is None for r in rows))

    def test_exit_masking_wrapper(self):
        rows = bench(["node"], wrapper=[sys.executable, "-c",
                      "import subprocess,sys;subprocess.run(sys.argv[1:])"])
        self.assertEqual(summarize(rows)["exit_mismatches"], 4)
        self.assertTrue(all(not r.passed for r in rows))

    def test_failed_filter_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "filter exited 9"):
            bench(["node"], reader=[sys.executable, "-c", "raise SystemExit(9)"])

    def test_lossy_baseline(self):
        self.assertTrue(all(not r.passed for r in bench(["node"], tail=1)))
