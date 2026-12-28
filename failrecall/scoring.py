"""Deterministic evidence checks. The raw run is a control, never a prediction."""
from dataclasses import asdict, dataclass
from functools import lru_cache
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
    raw_tokens: int | None = None
    filtered_tokens: int | None = None

    @property
    def passed(self) -> bool:
        return (not self.lost_tests and not self.lost_diagnostics
                and self.raw_exit == self.filtered_exit)

    def export(self) -> dict:
        data = dict(asdict(self), passed=self.passed)
        if self.raw_tokens is None:
            del data["raw_tokens"], data["filtered_tokens"]
        return data


@lru_cache(maxsize=2)
def encoder(name):
    if name not in ("o200k_base", "cl100k_base"):
        raise ValueError("unsupported token encoding")
    try:
        import tiktoken
    except ImportError as exc:
        raise ValueError("install the tokens extra with pip install 'failrecall[tokens]'") from exc
    try:
        return tiktoken.get_encoding(name)
    except Exception as exc:
        raise ValueError(f"cannot load {name}, check the tokenizer cache or network") from exc


def normalize(data: bytes) -> str:
    return ANSI.sub("", data.decode("utf-8", errors="replace")).replace("\r\n", "\n")


def missing(text: str, markers: tuple[str, ...]) -> list[str]:
    # A match for TestReadLong must not count as TestRead.
    return [m for m in markers if not re.search(r"(?<!\w)" + re.escape(m) + r"(?!\w)", text)]


def score(name: str, raw: bytes, filtered: bytes, expected: Evidence,
          raw_exit: int | None = None, filtered_exit: int | None = None, *,
          encoding: str | None = None) -> Result:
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
    counts = ()
    if encoding:
        tokenizer = encoder(encoding)
        counts = tuple(len(tokenizer.encode_ordinary(data.decode("utf-8", "replace")))
                       for data in (raw, filtered))
    return Result(name, len(expected.tests), len(expected.diagnostics),
                  missing(candidate, expected.tests), missing(candidate, expected.diagnostics),
                  raw_exit, filtered_exit, len(raw), len(filtered), *counts)


def summarize(rows: list[Result]) -> dict:
    tests = sum(r.tests for r in rows)
    diagnostics = sum(r.diagnostics for r in rows)
    totals = {}
    if rows and rows[0].raw_tokens is not None:
        before = sum(r.raw_tokens for r in rows)
        after = sum(r.filtered_tokens for r in rows)
        totals.update(raw_tokens=before, filtered_tokens=after, tokens_saved=before-after,
                      savings_percent=round(100 * (before-after) / before, 2))
    return {
        **totals,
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
