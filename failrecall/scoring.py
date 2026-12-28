"""Deterministic evidence checks. The raw run is a control, never a prediction."""
from dataclasses import asdict, dataclass
import re

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass(frozen=True)
class Evidence:
    tests: tuple[str, ...]
    diagnostics: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    name: str
    tests: int
    diagnostics: int
    lost_tests: list[str]
    lost_diagnostics: list[str]
    raw_exit: int | None
    filtered_exit: int | None
    raw_bytes: int
    filtered_bytes: int

    @property
    def passed(self) -> bool:
        return (not self.lost_tests and not self.lost_diagnostics
                and self.raw_exit == self.filtered_exit)

    def export(self) -> dict:
        return dict(asdict(self), passed=self.passed)


def normalize(data: bytes) -> str:
    return ANSI.sub("", data.decode("utf-8", errors="replace")).replace("\r\n", "\n")


def missing(text: str, markers: tuple[str, ...]) -> list[str]:
    # A match for TestReadLong must not count as TestRead.
    return [m for m in markers if not re.search(r"(?<!\w)" + re.escape(m) + r"(?!\w)", text)]


def score(name: str, raw: bytes, filtered: bytes, expected: Evidence,
          raw_exit: int | None = None, filtered_exit: int | None = None) -> Result:
    if (raw_exit is None) != (filtered_exit is None):
        raise ValueError("supply both exit codes or neither")
    if not expected.tests and not expected.diagnostics:
        raise ValueError("supply at least one test ID or diagnostic")
    for group in (expected.tests, expected.diagnostics):
        if any(not item.strip() for item in group) or len(set(group)) != len(group):
            raise ValueError("evidence markers must be nonempty and unique within each group")
    control = normalize(raw)
    absent = missing(control, expected.tests + expected.diagnostics)
    if absent:
        raise ValueError(f"{name}: missing in raw control: {', '.join(absent)}")
    candidate = normalize(filtered)
    return Result(name, len(expected.tests), len(expected.diagnostics),
                  missing(candidate, expected.tests), missing(candidate, expected.diagnostics),
                  raw_exit, filtered_exit, len(raw), len(filtered))


def summarize(rows: list[Result]) -> dict:
    tests = sum(r.tests for r in rows)
    diagnostics = sum(r.diagnostics for r in rows)
    return {
        "cases": len(rows),
        "passed": sum(r.passed for r in rows),
        "tests_kept": tests - sum(len(r.lost_tests) for r in rows),
        "tests_total": tests,
        "diagnostics_kept": diagnostics - sum(len(r.lost_diagnostics) for r in rows),
        "diagnostics_total": diagnostics,
        "exit_codes_compared": sum(r.raw_exit is not None for r in rows),
        "exit_mismatches": sum(r.raw_exit != r.filtered_exit for r in rows),
        "raw_bytes": sum(r.raw_bytes for r in rows),
        "filtered_bytes": sum(r.filtered_bytes for r in rows),
    }
