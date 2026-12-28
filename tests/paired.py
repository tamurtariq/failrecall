"""Capture synthetic logs once, then give each filter the same portable bytes."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from failrecall.bench import execute, resolve_command
from failrecall.compress import compress
from failrecall.fixtures import RUNNERS, SCENARIOS, make_case
from failrecall.scoring import score, summarize


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def portable(raw, cwd):
    text = raw.decode().replace("\r\n", "\n")
    for root in (cwd.as_uri(), str(cwd).replace("\\", "\\\\"), str(cwd), cwd.as_posix()):
        text = text.replace(root, "<work>")
    if re.search(r"(?i)[a-z]:[\\/]|/(?:Users|home|tmp|var|private)/", text):
        raise ValueError("portable path check failed")
    return text


def capture():
    logs = {}
    for runner in RUNNERS:
        for scenario in SCENARIOS:
            case = make_case(runner, scenario)
            with tempfile.TemporaryDirectory() as root:
                path = Path(root)
                (path / case.file).write_text(case.source, encoding="utf-8")
                if runner == "go":
                    (path / "go.mod").write_text("module example.invalid/cart\n\ngo 1.22\n")
                raw, code = execute(case.command, path)
                if code != 1:
                    raise RuntimeError(f"{case.name} control exited {code}")
                logs[case.name] = portable(raw, path)
    return logs


def compare(folder, logs, rtk):
    outputs = {"failrecall": {}, "rtk": {}}
    results = {mode: [] for mode in outputs}
    cmd = resolve_command([rtk, "log"])
    with tempfile.TemporaryDirectory() as root:
        for name, text in logs.items():
            raw = text.encode()
            expected = make_case(*name.split("/")).expected
            other, code = execute(cmd, Path(root), raw)
            if code:
                raise RuntimeError(f"rtk log exited {code}")
            if other.startswith(b"[rtk] /!\\ No hook installed"):
                other = other.partition(b"\n")[2]
            for mode, candidate in (("failrecall", compress(raw)), ("rtk", other)):
                outputs[mode][name] = portable(candidate, Path(root))
                results[mode].append(score(name, raw, outputs[mode][name].encode(),
                                           expected, encoding="o200k_base"))
    for mode, rows in results.items():
        summary = summarize(rows)
        print(mode, summary)
        write(folder / f"{mode}.json", outputs[mode])
        write(folder / f"{mode}-scores.json", {"encoding": "o200k_base", "summary": summary,
                                               "results": [r.export() for r in rows]})


def specialized(folder, logs, rtk):
    """Report the RTK runner-specific stdin filters separately from generic log."""
    with tempfile.TemporaryDirectory() as root:
        for runner, kind in (("pytest", "pytest"), ("go", "go-test")):
            rows = []
            cmd = resolve_command([rtk, "pipe", "-f", kind])
            for name, text in logs.items():
                if not name.startswith(runner + "/"):
                    continue
                raw = text.encode()
                other, code = execute(cmd, Path(root), raw)
                if code:
                    raise RuntimeError(f"{kind} filter exited {code}")
                if other.startswith(b"[rtk] /!\\ No hook installed"):
                    other = other.partition(b"\n")[2]
                candidate = portable(other, Path(root)).encode()
                rows.append(score(name, raw, candidate, make_case(*name.split("/")).expected,
                                  encoding="o200k_base"))
            print(kind, summarize(rows))
            write(folder / f"pipe-{kind}.json", {"encoding": "o200k_base",
                  "summary": summarize(rows), "results": [r.export() for r in rows]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--raw", type=Path, help="use a trusted capture instead of fresh tests")
    parser.add_argument("--rtk", default="rtk")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    corpus = json.loads(args.raw.read_text(encoding="utf-8")) if args.raw else capture()
    write(args.directory / "raw.json", corpus)
    compare(args.directory, corpus, args.rtk)
    specialized(args.directory, corpus, args.rtk)
