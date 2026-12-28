"""Run raw controls and candidates without invoking a shell."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .fixtures import Case, SCENARIOS, make_case
from .compress import compress
from .scoring import Result, score


def execute(argv: tuple[str, ...], folder: Path, data: bytes | None = None) -> tuple[bytes, int]:
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="",
               PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1", GOWORK="off",
               GOTOOLCHAIN="local", GOPROXY="off", GOFLAGS="")
    run = subprocess.run(argv, cwd=folder, env=env, input=data or b"", timeout=90,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return run.stdout, run.returncode


def trial(case: Case, tail: int | None, reader: tuple[str, ...],
          wrapper: tuple[str, ...], encoding=None, compact=False) -> Result:
    with tempfile.TemporaryDirectory(prefix="failrecall-") as tmp:
        cwd = Path(tmp)
        (cwd / case.file).write_text(case.source, encoding="utf-8")
        if case.name.startswith("go/"):
            (cwd / "go.mod").write_text("module example.invalid/cart\n\ngo 1.22\n", encoding="utf-8")
        raw, code = execute(case.command, cwd)
        if code == 0:
            raise ValueError(f"{case.name}: control unexpectedly passed")
        # Reject broken tools, missing dependencies and changed report formats first.
        control = score(case.name, raw, raw, case.expected, code, code,
                        encoding=encoding if not (reader or wrapper or tail or compact) else None)
        if wrapper:
            candidate, new_code = execute(wrapper + case.command, cwd)
            return score(case.name, raw, candidate, case.expected, code, new_code, encoding=encoding)
        if compact:
            candidate = compress(raw)
        elif reader:
            candidate, filter_code = execute(reader, cwd, raw)
            if filter_code != 0:
                raise ValueError(f"{case.name}: stdin filter exited {filter_code}")
        elif tail is not None:
            candidate = b"".join(raw.splitlines(keepends=True)[-tail:])
        else:
            return control
        # A log reader's exit code says nothing about the underlying test command.
        return score(case.name, raw, candidate, case.expected, encoding=encoding)


def resolve_command(argv: list[str] | None) -> tuple[str, ...]:
    if not argv:
        return ()
    binary = shutil.which(argv[0])
    if not binary:
        raise ValueError(f"executable not found: {argv[0]}")
    return (str(Path(binary).absolute()), *argv[1:])


def bench(runners, tail=None, reader=None, wrapper=None, encoding=None, *, compact=False):
    reader = resolve_command(reader)
    wrapper = resolve_command(wrapper)
    return [trial(make_case(runner, kind), tail, reader, wrapper, encoding, compact)
            for runner in runners for kind in SCENARIOS]
