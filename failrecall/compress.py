"""Conservative, format-aware log compaction. Never consult benchmark markers."""
import re
import subprocess
import sys

from .scoring import ANSI

_COUNTER = re.compile(r"((?:# )?[a-zA-Z][a-zA-Z _-]{1,70} )([0-9]{1,12})")
_PROGRESS = re.compile(r"(?:# )?(?:progress|processed|processing|read|step|iteration|batch|record|row)\b", re.I)
_SENSITIVE = re.compile(r"fail|err|warn|except|assert|expect|status|exit|code|test|denied|fatal", re.I)
_GO_FAIL = re.compile(r"\s*--- FAIL: (\S+) \([0-9.]+s\)")
_PY_TITLE = re.compile(r"_+ (.+?) _+")
_PY_RAISE = re.compile(r"""\s*raise (\w+)\((['"])([^'"]*)\2\)""")


def _counters(lines):
    """Fold only plain, unit-increment progressions. Keep both ends and gaps."""
    i = 0
    while i < len(lines):
        match = _COUNTER.fullmatch(lines[i])
        if match and _PROGRESS.match(match[1]) and not _SENSITIVE.search(match[1]):
            prefix, start = match[1], int(match[2])
            j = i + 1
            while j < len(lines) and lines[j] == prefix + str(start + j - i):
                j += 1
            if j - i >= 8:
                yield lines[i]
                yield f"[... {j - i - 2} sequential lines omitted ...]"
                yield lines[j - 1]
                i = j
                continue
        yield lines[i]
        i += 1


def _pytest(lines):
    # Exact, adjacent traceback evidence makes the plain short-summary row redundant.
    reported = set()
    summary = False
    for i, line in enumerate(lines):
        if re.fullmatch(r"=+ (?:FAILURES|ERRORS|short test summary info) =+", line):
            summary = "short test summary" in line
            continue
        if re.fullmatch(r"[.FsExXS]+ +\[\s*\d+%\]", line):
            continue
        if re.fullmatch(r"-+ Captured (stdout|stderr|log) (call|setup|teardown) -+", line):
            yield line.strip("- ")
            continue
        title = _PY_TITLE.fullmatch(line)
        if title:
            if i + 1 < len(lines) and lines[i + 1].endswith(": in " + title[1]):
                continue
            yield title[1]
            continue
        # Only elide literal source when the exception repeats it exactly.
        raised = _PY_RAISE.fullmatch(line)
        if raised and i + 1 < len(lines) and lines[i + 1] == f"E   {raised[1]}: {raised[3]}":
            continue
        if line.startswith("E   ") and i:
            prev = i - 2 if i > 1 and _PY_RAISE.fullmatch(lines[i - 1]) else i - 1
            loc = re.fullmatch(r"(.+\.py):\d+: in (\w+)", lines[prev])
            if loc:
                reported.add(f"FAILED {loc[1]}::{loc[2]} - {line[4:]}")
        if summary and line in reported:
            continue
        yield line


def _go(lines):
    pending = None
    for i, line in enumerate(lines):
        start = re.fullmatch(r"=== RUN\s+(\S+)", line)
        if line.startswith("==="):
            pending = (i, start[1]) if start else None
        fail = _GO_FAIL.fullmatch(line)
        if fail:
            if pending and pending[1] == fail[1]:
                lines[pending[0]] = "FAIL " + fail[1]
                lines[i] = None
            else:
                lines[i] = "FAIL " + fail[1]
            pending = None
        elif line == "FAIL":
            lines[i] = None
        elif line.startswith("FAIL\t"):
            lines[i] = re.sub(r"\t[0-9.]+s$", "", line)
    yield from (s for s in lines if s is not None)


def _tap(lines):
    in_stack = False
    for i, line in enumerate(lines):
        if not line.startswith("    "):
            in_stack = line == "  stack: |-"
        if line in ("TAP version 13", "  ---", "  ...", "  type: 'test'",
                    "  failureType: 'testCodeFailure'", "  stack: |-"):
            continue
        if re.fullmatch(r"(?:# |  )duration_ms:? [\d.]+", line):
            continue
        if re.fullmatch(r"# (?:suites|cancelled|skipped|todo) 0", line):
            continue
        if line.startswith("# Subtest: ") and i + 1 < len(lines):
            if lines[i + 1].startswith("not ok ") and re.sub(
                    r"^not ok \d+ - ", "", lines[i + 1]) == line[11:]:
                continue
        if not in_stack:
            yield line
            continue
        if re.fullmatch(r"    (?:async )?[\w.<>]+ \(node:(?:internal/[\w./-]+|async_hooks):\d+:\d+\)", line):
            continue
        if line.startswith("    TestContext.<anonymous> (") and line.endswith(")"):
            yield "  at " + line.partition("(")[2][:-1]
            continue
        yield line


def compress(raw: bytes, keep=()) -> bytes:
    """Pass through unknown, binary, larger or protected-text-losing candidates."""
    if any(not marker.strip() for marker in keep):
        raise ValueError("--keep needs nonblank text")
    if b"\0" in raw:
        return raw
    try:
        text = ANSI.sub("", raw.decode("utf-8")).replace("\r\n", "\n")
    except UnicodeDecodeError:
        return raw
    lines = text.split("\n")
    if lines[0] == "TAP version 13" and any(s.startswith("not ok ") for s in lines):
        transform = _tap
    elif any(_GO_FAIL.fullmatch(s) for s in lines):
        transform = _go
    elif any(re.fullmatch(r"=+ (FAILURES|ERRORS) =+", s) for s in lines):
        transform = _pytest
    else:
        return raw
    result = "\n".join(transform(list(_counters(lines))))
    candidate = result.encode("utf-8")
    if not result.strip() or len(candidate) >= len(raw):
        return raw
    if any(result.count(m) < text.count(m) or
           candidate.count(m.encode()) < raw.count(m.encode()) for m in keep):
        return raw
    return candidate


def run(argv, keep=()):
    """Run a finite command with combined output. Propagate its failure status."""
    if not argv:
        raise ValueError("run requires a command after --")
    if any(not marker.strip() for marker in keep):
        raise ValueError("--keep needs nonblank text")
    child = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    sys.stdout.buffer.write(compress(child.stdout, keep))
    return child.returncode if child.returncode >= 0 else 128 - child.returncode
