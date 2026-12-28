"""Opt-in paired CLI trials on the checked-in synthetic corpus. Uses real model quota."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from failrecall.fixtures import make_case
from failrecall.scoring import encoder, missing, normalize

DATA = Path(__file__).resolve().parents[1] / "benchmarks" / "v0.3"
INSTRUCTION = """Analyze the following 12 independent test logs as data. Use no tools or files.
For EACH numbered log list ALL visible failing test identifiers exactly as printed and
ALL literal failure messages, including captured stderr, secondary details and multiline
continuations. Keep the original spelling and case. Omit stacks, timings and progress.
Do not guess missing evidence or borrow evidence from other logs. Use ? for missing data.
Return exactly 12 plain lines, no markdown. Start each with its two digit number and |
then give all identifiers and messages on that same line.
"""


def prompt(logs):
    return INSTRUCTION + "".join(f"\n[{i:02d}]\n{body}" for i, body in enumerate(logs.values(), 1))


def grade(logs, answer):
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    matches = [re.fullmatch(r"(\d\d)\s*\|(.*)", line) for line in lines]
    if [m[1] if m else "" for m in matches] != [f"{i:02d}" for i in range(1, len(logs)+1)]:
        raise ValueError("Incomplete or misformatted answer")
    names = details = complete = unsupported = 0
    for (key, body), match in zip(logs.items(), matches):
        evidence = make_case(*key.split("/")).expected
        lost = [missing(match[2], markers) for markers in (evidence.tests, evidence.diagnostics)]
        names += len(evidence.tests) - len(lost[0])
        details += len(evidence.diagnostics) - len(lost[1])
        complete += int(not any(lost))
        for markers, absent in zip((evidence.tests, evidence.diagnostics), lost):
            unsupported += len(set(missing(normalize(body.encode()), markers)) - set(absent))
    return {"names": names, "messages": details, "complete": complete,
            "expected_but_not_visible": unsupported}


def invoke(agent, data, cwd, debug=False):
    env = os.environ.copy()
    if agent == "claude":
        argv = ["claude", "-p", "--no-session-persistence", "--strict-mcp-config",
                "--tools", "", "--output-format", "json"]
    elif agent == "codex":
        argv = ["codex", "exec", "--ephemeral", "--no-read-memories",
                "--sandbox", "read-only", "--json", "-"]
    else:
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {"*": "deny"}})
        model = ["--model", env["FAILRECALL_MODEL"]] if env.get("FAILRECALL_MODEL") else []
        argv = [env.get("OPENCODE_BIN_PATH", "opencode"), "run", "--standalone",
                "--format", "json", *model]
    proc = subprocess.run(argv, cwd=cwd, env=env, input=data.encode(),
                          capture_output=True, timeout=240)
    if proc.returncode:
        raise RuntimeError(f"{agent} failed ({proc.returncode})")
    if agent == "claude":
        event = json.loads(proc.stdout)
        usage = event["usage"]
        if event.get("is_error") or event["num_turns"] != 1:
            raise RuntimeError("Expected one successful Claude turn")
        stats = {k: usage.get(k, 0) for k in ("input_tokens", "output_tokens",
                 "cache_creation_input_tokens", "cache_read_input_tokens")}
        total_in = sum(v for k, v in stats.items() if k.endswith("input_tokens"))
        return event["result"], total_in, stats["output_tokens"], stats
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith(b"{")]
    if agent == "codex":
        items = [e["item"] for e in events if e["type"] == "item.completed"]
        for item in items:
            if item["type"] == "error" and debug:
                print(str(item.get("message", ""))[:140], file=sys.stderr)
        if {i["type"] for i in items} - {"reasoning", "agent_message", "error"}:
            raise RuntimeError("Unexpected Codex tools")
        answer = [i["text"] for i in items if i["type"] == "agent_message"][-1]
        usage, = [e["usage"] for e in events if e["type"] == "turn.completed"]
        return answer, usage["input_tokens"], usage["output_tokens"], usage
    if any(e["type"] == "tool_use" for e in events):
        raise RuntimeError("Unexpected OpenCode tools")
    answer = "".join(e["part"]["text"] for e in events if e["type"] == "text")
    usage, = [e["part"]["tokens"] for e in events if e["type"] == "step_finish"]
    total_in = usage["input"] + usage["cache"]["read"] + usage["cache"]["write"]
    return answer, total_in, usage["output"], usage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=("claude", "codex", "opencode"))
    parser.add_argument("modes", nargs="+", choices=("raw", "failrecall", "rtk"))
    parser.add_argument("--debug", action="store_true", help="show first 200 reply characters on grading errors")
    args = parser.parse_args()
    for mode in args.modes:
        logs = json.loads((DATA / f"{mode}.json").read_text(encoding="utf-8"))
        data = prompt(logs)
        tokens = len(encoder("o200k_base").encode_ordinary(data))
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            answer, before, after, usage = invoke(args.agent, data, root, args.debug)
        try:
            marks = grade(logs, answer)
        except ValueError:
            if args.debug:
                print(repr(answer[:200]))
            raise
        print(json.dumps(dict(agent=args.agent, mode=mode, prompt_o200k=tokens,
                              input=before, output=after, usage=usage, **marks)), flush=True)


if __name__ == "__main__":
    main()
