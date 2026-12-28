"""Replay upstream tests in disposable directories, with no network needed after cloning."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile

from failrecall.bench import execute, resolve_command
from failrecall.compress import compress
from failrecall.scoring import encoder
from tests.paired import portable, write


@dataclass(frozen=True)
class Replay:
    name: str
    repository: str
    commit: str
    source: str
    command: tuple[str, ...]


PY = (sys.executable, "-m", "pytest", "-q", "--color=no", "--tb=short")
GO = ("go", "test", "-count=1", "-v")
NODE = ("node", "--test", "--test-reporter=tap")
PROJECTS = [
    Replay("bucket", "more-itertools/more-itertools",
           "67fcf640477c78605580f5ee703a54c73c1e7a8a", "more_itertools/more.py",
           (*PY, "tests/test_more.py::BucketTests")),
    Replay("exceptions", "more-itertools/more-itertools",
           "def2dabea858b6ecb84ee0c52e6e07929f2c409c", "more_itertools/more.py",
           (*PY, "tests/test_more.py::OneTests", "tests/test_more.py::OnlyTests")),
    Replay("bytes", "dustin/go-humanize",
           "71f653b2f435ca3898cffe7097697aa59227a87e", "bytes.go",
           (*GO, "-run", "Test.*Byte", ".")),
    Replay("micro", "dustin/go-humanize",
           "d02cffb61101b0ade0441980df6caac451df52a5", "si.go",
           (*GO, "-run", "Test.*SI", ".")),
    Replay("plugin", "fastify/fastify-plugin",
           "7ba9af53e3c400588e844f9f2e497a9b069759cc", "lib/getPluginName.js",
           (*NODE, "test/extractPluginName.test.js")),
    Replay("media", "fastify/fast-content-type-parse",
           "3bd7cfe2bf1efcd4a466270878e05c22ff685706", "index.js",
           (*NODE, "--test-name-pattern=^parse$",
            "test/index.test.js")),
]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], timeout=45)


def materialize(repo, replay, folder):
    import io
    import tarfile
    archive = git(repo, "archive", "--format=tar", replay.commit)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for entry in tar:
            if not entry.isfile() or not entry.name.endswith((".py", ".js", ".json", ".go", "go.mod")):
                continue
            dest = (folder / entry.name).resolve()
            if not dest.is_relative_to(folder.resolve()):
                raise ValueError("invalid archive path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tar.extractfile(entry).read())


def capture(repos, replay, rtk, failrecall):
    repo = repos / replay.repository.split("/")[-1]
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        materialize(repo, replay, cwd)
        ok, code = execute(replay.command, cwd)
        if code:
            raise RuntimeError(f"{replay.name} control failed: {ok[-600:]!r}")
        (cwd / replay.source).write_bytes(git(repo, "show", f"{replay.commit}^:{replay.source}"))
        raw, status = execute(replay.command, cwd)
        if status != 1:
            raise RuntimeError(f"{replay.name} expected regression, got {status}: {raw[-450:]!r}")
        if replay.command[:3] == PY[:3]:
            rival = (*rtk, "pytest", *replay.command[3:])
        elif replay.command[0] == "go":
            rival = (*rtk, *replay.command)
        else:
            rival = (*rtk, "test", *replay.command)
        runs = {}
        for label, command in (("rtk-native", rival),
                               ("failrecall-run", (*failrecall, "run", "--", *replay.command))):
            out, code = execute(command, cwd)
            runs[label] = (portable(strip_notice(out), cwd), code)
        return portable(raw, cwd), runs


def strip_notice(out):
    if out.startswith(b"[rtk] /!\\ No hook installed"):
        return out.partition(b"\n")[2]
    return out


def evidence(name, text):
    """Extract independent literal checks from the raw failure reports."""
    import re
    if name in ("bucket", "exceptions"):
        names = [n.partition("::")[2].replace("::", ".")
                 for n in re.findall(r"^FAILED (\S+)", text, re.M)]
        messages = re.findall(r"^E   (\w+(?:Error|Exception): .+)$", text, re.M)
    elif name in ("bytes", "micro"):
        names = re.findall(r"^--- FAIL: (\S+)", text, re.M)
        messages = re.findall(r"^ +\S+_test\.go:\d+: (.+)$", text, re.M)
    else:
        names = re.findall(r"^ *not ok \d+ - (.+)$", text, re.M)
        messages = re.findall(r"^ +error: '(.+)'$", text, re.M)
        extras = {"plugin": ["Expected values to be strictly equal:", "expected: 'my-plugin'",
                             "actual: 'plugin'"],
                  "media": ["Expected values to be loosely deep-equal:", "charset: 'latin1'",
                            "charset: 'utf-8'"]}
        messages.extend(extras[name])
    if (not names or not all(names) or not messages or any(m not in text for m in messages)
            or any(n not in text.replace("::", ".") for n in names)):
        raise ValueError(f"{name}: incomplete evidence")
    return names, messages


def retained(markers, text):
    from collections import Counter
    return sum(min(text.count(marker), count) for marker, count in Counter(markers).items())


def measure(replay, raw, commands, directory, runs, output):
    tokens = encoder("o200k_base")
    count = lambda data: len(tokens.encode_ordinary(data))
    names, messages = evidence(replay.name, raw)
    variants = {"failrecall": compress(raw.encode()).decode()}
    for label, command in commands.items():
        out, status = execute(command, directory, raw.encode())
        if status:
            raise RuntimeError(f"{label} exited {status}")
        variants[label] = portable(strip_notice(out), directory)
    variants.update({label: data for label, (data, _) in runs.items()})
    result = {"case": replay.name, "repository": replay.repository, "commit": replay.commit,
              "control_exit": 0, "regression_exit": 1, "tokens": count(raw),
              "names": len(names), "messages": len(messages), "filters": {}}
    for label, out in variants.items():
        (output / f"{replay.name}-{label}.txt").write_text(out, encoding="utf-8", newline="\n")
        result["filters"][label] = {"tokens": count(out), "names": retained(names, out.replace("::", ".")),
                                    "messages": retained(messages, out)}
        if label in runs:
            result["filters"][label]["exit"] = runs[label][1]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", type=Path)
    parser.add_argument("output", type=Path, help="directory for local logs and report")
    parser.add_argument("--rtk", default="rtk")
    parser.add_argument("--failrecall", default="failrecall")
    parser.add_argument("--baseline", help="path to the v0.3 executable")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for replay in PROJECTS:
        text, runs = capture(args.repos, replay, resolve_command([args.rtk]),
                             resolve_command([args.failrecall]))
        (args.output / (replay.name + ".txt")).write_text(text, encoding="utf-8", newline="\n")
        commands = {"rtk-log": resolve_command([args.rtk, "log"])}
        if replay.command[:1] != ("node",):
            kind = "go-test" if replay.command[:1] == ("go",) else "pytest"
            commands["rtk-pipe"] = resolve_command([args.rtk, "pipe", "-f", kind])
        if args.baseline:
            commands["baseline"] = resolve_command([args.baseline, "compress"])
        with tempfile.TemporaryDirectory() as folder:
            row = measure(replay, text, commands, Path(folder), runs, args.output)
        rows.append(row)
        print(replay.name, row["tokens"], row["filters"], flush=True)
    write(args.output / "results.json", {"encoding": "o200k_base", "cases": rows})


if __name__ == "__main__":
    main()
