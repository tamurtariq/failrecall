"""FailRecall command line."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import __version__
from .bench import bench
from .compress import compress, run
from .integration import FILES, handle, integrate
from .fixtures import RUNNERS, make_case
from .scoring import Evidence, score, summarize


def parser():
    cli = argparse.ArgumentParser(prog="failrecall",
        description="Compress failing test logs and check which evidence survives.")
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("integrate", help="manage project hooks in the current directory")
    setup.add_argument("action", choices=("install", "status", "remove"))
    setup.add_argument("agent", choices=FILES)
    event = commands.add_parser("hook", help="read one agent event from stdin")
    event.add_argument("agent", choices=FILES)
    safety = argparse.ArgumentParser(add_help=False)
    safety.add_argument("--mode", choices=("auto", "standard", "compact"), default="auto",
                        help="share repeated stack frames on large logs, never, or whenever smaller")
    safety.add_argument("--keep", action="append", default=[], metavar="TEXT",
                        help="fall back to the original log if this text loses occurrences")
    compact = commands.add_parser("compress", parents=[safety], help="shorten a file or stdin")
    compact.add_argument("path", type=Path, nargs="?", help="read a file instead of stdin")
    wrap = commands.add_parser("run", parents=[safety], help="compress command output and keep its exit code")
    wrap.add_argument("argv", nargs=argparse.REMAINDER, help="-- PROGRAM ARG ...")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print a machine-readable report")
    common.add_argument("--tokens", nargs="?", const="o200k_base",
                        choices=("o200k_base", "cl100k_base"),
                        help="count log tokens with optional tiktoken (default o200k_base)")
    demo = commands.add_parser("demo", parents=[common], help="check a recorded example")
    demo.add_argument("--case", choices=("checkout", "log", "pairs"), default="checkout")
    files = commands.add_parser("compare", parents=[common], help="compare two saved logs")
    files.add_argument("raw", type=Path)
    files.add_argument("filtered", type=Path)
    files.add_argument("--test", action="append", default=[], help="required test name (repeatable)")
    files.add_argument("--diagnostic", action="append", default=[],
                       help="required literal diagnostic (repeatable)")
    files.add_argument("--raw-exit", type=int)
    files.add_argument("--filtered-exit", type=int)
    live = commands.add_parser("bench", parents=[common], help="run intentionally failing fixtures")
    live.add_argument("--runner", choices=(*RUNNERS, "all"), default="all")
    modes = live.add_mutually_exclusive_group()
    modes.add_argument("--compress", action="store_true", help="score the built-in compressor")
    modes.add_argument("--tail", type=int, metavar="N", help="retain the last N lines")
    modes.add_argument("--filter", nargs=argparse.REMAINDER, metavar="PROGRAM",
                       help="pipe combined log to this command (must be last)")
    modes.add_argument("--wrapper", nargs=argparse.REMAINDER, metavar="PROGRAM",
                       help="prefix the live test command with this program (must be last)")
    return cli


def evaluate(args):
    if args.command == "demo":
        if args.case != "checkout":
            data = json.loads(Path(__file__).with_name("go.json").read_bytes())
            markers = make_case("go", "multiple").expected
            return args.case, [score("go/multiple", data["raw"].encode(),
                                     data[args.case].encode(), markers, encoding=args.tokens)]
        raw = b"FAIL TestCart: expected 4200 cents\nFAIL TestTax: expected CAD\n"
        filtered = b"FAIL TestCart: expected 4200 cents\n"
        expected = Evidence(("TestCart", "TestTax"), ("expected 4200 cents", "expected CAD"))
        return "demo", [score("checkout", raw, filtered, expected, 1, 0, encoding=args.tokens)]
    if args.command == "compare":
        expected = Evidence(tuple(args.test), tuple(args.diagnostic))
        return "files", [score("saved logs", args.raw.read_bytes(), args.filtered.read_bytes(),
                               expected, args.raw_exit, args.filtered_exit, encoding=args.tokens)]

    if args.filter == [] or args.wrapper == []:
        raise ValueError("expected an executable and optional arguments")
    if args.tail is not None and args.tail < 1:
        raise ValueError("--tail must be positive")
    runners = RUNNERS if args.runner == "all" else [args.runner]
    mode = "wrapper" if args.wrapper else "filter" if args.filter else "control"
    if args.tail:
        mode = f"tail-{args.tail}"
    if args.compress:
        mode = "compress"
    return mode, bench(runners, args.tail, args.filter, args.wrapper, args.tokens,
                       compact=args.compress)


def report(mode, rows, as_json, encoding=None):
    s = summarize(rows)
    if encoding:
        s["encoding"] = encoding
    if as_json:
        print(json.dumps({"version": __version__, "mode": mode, "summary": s,
                          "results": [row.export() for row in rows]}, indent=2))
        return
    print(f"FailRecall {__version__}   /   {mode}")
    if encoding:
        print(f"Log tokens ({encoding})   {s['raw_tokens']} -> {s['filtered_tokens']}   "
              f"({s['savings_percent']:.2f}% saved)")
    print()
    print(f"{'Case':<22}{'Tests':>9}{'Details':>10}{'Exit':>11}{'Bytes kept':>14}   Result")
    for row in rows:
        tests = f"{row.tests-len(row.lost_tests)}/{row.tests}"
        details = f"{row.diagnostics-len(row.lost_diagnostics)}/{row.diagnostics}"
        status = f"{row.raw_exit}->{row.filtered_exit}" if row.raw_exit is not None else "-"
        ratio = f"{row.filtered_bytes/row.raw_bytes:.1%}"
        print(f"{row.name:<22}{tests:>9}{details:>10}{status:>11}{ratio:>14}   "
              + ("PASS" if row.passed else "LOSS"))
        if row.lost_tests:
            print("  Missing tests      " + ", ".join(row.lost_tests))
        if row.lost_diagnostics:
            print("  Missing details    " + ", ".join(row.lost_diagnostics))
    print(f"\n{s['passed']}/{s['cases']} intact   |   "
          f"{s['tests_kept']}/{s['tests_total']} test names   |   "
          f"{s['diagnostics_kept']}/{s['diagnostics_total']} diagnostics")
    if not s["exit_codes_compared"]:
        print("Exit codes were not compared.")


def parse_cli(argv):
    # argparse consumes a nested '--' even for an optional REMAINDER argument.
    # Parse the executable alone, then pass the rest to the program verbatim.
    if argv[:1] == ["bench"]:
        for index, flag in enumerate(argv):
            if flag in ("--wrapper", "--filter") and index + 1 < len(argv):
                args = parser().parse_args(argv[:index + 2])
                getattr(args, flag[2:]).extend(argv[index + 2:])
                return args
    return parser().parse_args(argv)


def main(argv=None):
    args = parse_cli(list(sys.argv[1:] if argv is None else argv))
    try:
        if args.command == "integrate":
            status = integrate(Path.cwd(), args.agent, args.action)
            print(f"{args.agent}  {status}  {FILES[args.agent]}")
            if args.action == "install":
                print("Restart the agent with failrecall on PATH. Review pending project hooks and trust prompts.")
            return 0
        if args.command == "hook":
            handle(args.agent)
            return 0
        if args.command == "compress":
            raw = args.path.read_bytes() if args.path else sys.stdin.buffer.read()
            sys.stdout.buffer.write(compress(raw, args.keep, args.mode))
            return 0
        if args.command == "run":
            return run(args.argv[1:] if args.argv[:1] == ["--"] else args.argv, args.keep, args.mode)
        mode, rows = evaluate(args)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        message = str(exc)
        if isinstance(exc, subprocess.TimeoutExpired):
            message = "command timed out after 90 seconds"
        if getattr(args, "json", False):
            print(json.dumps({"error": message}))
        else:
            print(f"failrecall: {message}", file=sys.stderr)
        return 2
    report(mode, rows, args.json, args.tokens)
    return 0 if all(row.passed for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
