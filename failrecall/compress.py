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
    passed = 0
    for i, line in enumerate(lines):
        if line is None:
            continue
        start = re.fullmatch(r"=== RUN\s+(\S+)", line)
        if start and i+1 < len(lines) and re.fullmatch(
                r"--- PASS: " + re.escape(start[1]) + r" \([0-9.]+s\)", lines[i+1]):
            lines[i] = lines[i+1] = pending = None
            passed += 1
            continue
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
    if passed:
        yield f"[{passed} passing tests omitted]\n"


def _tap(lines):
    # Only fold a passing block with the exact standard metadata and no diagnostics.
    skip = 0
    stack_depth = None
    for i, line in enumerate(lines):
        if i < skip:
            continue
        body = line.lstrip(" ")
        depth = len(line) - len(body)
        pad = " " * depth
        if stack_depth is not None and depth <= stack_depth:
            stack_depth = None
        if body.startswith("# Subtest: ") and i+1 < len(lines):
            name = body[11:]
            if re.fullmatch(pad + r"not ok \d+ - " + re.escape(name), lines[i+1]):
                continue
            if (i+5 < len(lines) and re.fullmatch(pad + r"ok \d+ - " + re.escape(name), lines[i+1])
                    and lines[i+2] == pad + "  ---"
                    and re.fullmatch(pad + r"  duration_ms: [\d.]+", lines[i+3])
                    and lines[i+4:i+6] == [pad + "  type: 'test'", pad + "  ..."]):
                skip = i+6
                continue
        if depth % 4 == 2:
            if body == "stack: |-":
                stack_depth = depth
                continue
            if body in ("---", "...", "type: 'test'", "failureType: 'testCodeFailure'"):
                continue
            if re.fullmatch(r"duration_ms: [\d.]+", body):
                continue
        if line == "TAP version 13" or re.fullmatch(r"# duration_ms [\d.]+", line):
            continue
        if re.fullmatch(r"# (?:suites|cancelled|skipped|todo) 0", line):
            continue
        if stack_depth is None:
            yield line
            continue
        if re.fullmatch(r"(?:async )?[\w.<>]+ \(node:(?:internal/[\w./-]+|async_hooks):\d+:\d+\)", body):
            continue
        if body.startswith("TestContext.<anonymous> (") and body.endswith(")"):
            yield " " * stack_depth + "at " + body.partition("(")[2][:-1]
            continue
        yield line


def _runner(lines):
    """Identify human-readable runner reports by paired signatures."""
    def has(pattern):
        return any(re.fullmatch(pattern, line) for line in lines)

    if has(r" *FAIL +.+") and has(r"Tests: +\d+ failed, .+"):
        return r" *PASS +.+| *[✓✔] .+ \(\d+ ms\)|Time: +[\d.]+ s.*|Ran all test suites\."
    if has(r" *FAIL +.+") and has(r" +Tests +\d+ failed.*"):
        return r" *✓ .+ \d+ms| *Start at +[\d:]+| *Duration +[\d.]+[ms]+ .*"
    if has(r"test result: FAILED\..*") and has(r"test \S+ \.\.\. FAILED"):
        return r"test \S+ \.\.\. ok| *Finished .+ target\(s\) in [\d.]+s"
    if has(r"\[INFO\] BUILD FAILURE") and has(r"\[ERROR\] Tests run: \d+, Failures: .*"):
        return (r"\[INFO\] (?:-+|Building .+|Running \S+|Total time: +[\d.]+ s|"
                r"Tests run: \d+, Failures: 0, Errors: 0, Skipped: 0.*)")


def _share(lines):
    """Reference only exact repeated frames. Keep every assertion and failure name in place."""
    from collections import Counter
    if any("[frame " in s for s in lines):
        return lines
    counts = Counter(s for s in lines if re.fullmatch(
        r"\s*(?:at .+:\d+(?::\d+)?\)?|[\w.<>]+(?: \[as \w+\])? \(.+:\d+:\d+\))", s))
    refs = {}
    result = []
    for line in lines:
        if counts[line] >= 3 and len(line.strip()) >= 24:
            if line not in refs:
                refs[line] = f"[frame {len(refs)+1}]"
                line += " " + refs[line]
            else:
                line = line[:len(line)-len(line.lstrip())] + refs[line]
        result.append(line)
    return result


def compress(raw: bytes, keep=(), mode="auto") -> bytes:
    """Pass through unknown, binary, larger or protected-text-losing candidates."""
    if mode not in ("auto", "standard", "compact"):
        raise ValueError("unknown compression mode")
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
    elif pattern := _runner(lines):
        def transform(report):
            yield from (s for s in report if not re.fullmatch(pattern, s))
    else:
        return raw
    report = list(transform(list(_counters(lines))))
    result = "\n".join(report)
    if mode == "compact" or (mode == "auto" and len(raw) >= 4096):
        shared = "\n".join(_share(report))
        if len(shared.encode()) < len(result.encode()):
            result = shared
    candidate = result.encode("utf-8")
    if not result.strip() or len(candidate) >= len(raw):
        return raw
    if any(result.count(m) < text.count(m) or
           candidate.count(m.encode()) < raw.count(m.encode()) for m in keep):
        return raw
    return candidate


def run(argv, keep=(), mode="auto"):
    """Run a finite command with combined output. Propagate its failure status."""
    if not argv:
        raise ValueError("run requires a command after --")
    if any(not marker.strip() for marker in keep):
        raise ValueError("--keep needs nonblank text")
    child = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    sys.stdout.buffer.write(compress(child.stdout, keep, mode))
    return child.returncode if child.returncode >= 0 else 128 - child.returncode
