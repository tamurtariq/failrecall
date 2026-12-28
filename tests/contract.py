"""Check the public CLI as a subprocess. No third-party test libraries needed."""
import json
import subprocess
import sys


def report(code, *args):
    command = [sys.executable, "-m", "failrecall", *args, "--json"]
    completed = subprocess.run(command, capture_output=True, timeout=240)
    if completed.returncode != code:
        raise RuntimeError(f"{command}: {completed.returncode}, expected {code}: "
                           f"{completed.stderr!r} {completed.stdout!r}")
    return json.loads(completed.stdout)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


raw = report(0, "bench")["summary"]
require(raw["cases"] == raw["passed"] == 12, "all raw controls must pass")
require(raw["tests_kept"] == raw["tests_total"] == 21, "expected 21 test names")
require(raw["diagnostics_kept"] == raw["diagnostics_total"] == 27, "expected 27 diagnostics")
require(raw["exit_mismatches"] == 0, "control exit mismatch")
loss = report(1, "bench", "--tail", "1")["summary"]
require(loss["passed"] == 0 and loss["cases"] == 12, "single-line tails must lose evidence")
require(report(1, "demo")["summary"]["exit_mismatches"] == 1, "demo must flag a false green")
require("error" in report(2, "bench", "--tail", "0"), "invalid input must return an error")
print("All CLI contracts passed.")
