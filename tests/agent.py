"""Opt-in integration check. Sends a synthetic task to a configured CLI provider."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

COMMANDS = [f"python -m failrecall demo --case {case} --tokens" for case in ("log", "pairs")]
PROMPT = (
    "This is an isolated CLI compatibility check. Use your shell to run exactly these "
    "two commands separately in order. A loss returns exit code 1 by design. Continue "
    "with the second command even if the first fails. Do not read files or use any other "
    "commands, tools or edits.\n" + "\n".join(COMMANDS) +
    "\nFrom their output return only two lines, one per case, with the case label, "
    "PASS or LOSS, raw and filtered token counts, savings percentage, all missing "
    "test names and exact missing messages if any. If blocked, state the error."
)


def invocation(agent, env):
    if agent == "claude":
        return ["claude", "-p", PROMPT, "--no-session-persistence", "--strict-mcp-config",
                "--output-format", "stream-json", "--verbose", "--tools", "Bash",
                "--permission-mode", "dontAsk", "--allowedTools",
                *(f"Bash({cmd})" for cmd in COMMANDS)]
    if agent == "codex":
        return ["codex", "exec", "--ephemeral", "--no-read-memories",
                "--approve-for-me", "--json", PROMPT]
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {
        "*": "deny", "bash": {"*": "deny", **dict.fromkeys(COMMANDS, "allow")}}})
    options = ["--model", env["FAILRECALL_MODEL"]] if env.get("FAILRECALL_MODEL") else []
    return [env.get("OPENCODE_BIN_PATH", "opencode"), "run", "--standalone",
            "--format", "json", *options, PROMPT]


def observe(agent, events):
    answer, calls, outputs = "", [], []
    usage = {}
    for event in events:
        kind = event.get("type")
        if agent == "claude":
            if kind == "result":
                answer = event.get("result", "")
                stats = event.get("usage", {})
                usage = {k: stats[k] for k in ("input_tokens", "output_tokens",
                         "cache_creation_input_tokens", "cache_read_input_tokens") if k in stats}
            for part in event.get("message", {}).get("content", []):
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use":
                    calls.append(part["input"].get("command", ""))
                if part.get("type") == "tool_result":
                    outputs.append(str(part["content"]))
        elif agent == "codex":
            if kind == "turn.completed":
                usage = event["usage"]
            if kind == "item.completed":
                item = event["item"]
                if item["type"] == "command_execution":
                    calls.append(item["command"])
                    outputs.append(item.get("aggregated_output", ""))
                if item["type"] == "agent_message":
                    answer = item["text"]
        else:
            part = event.get("part", {})
            if kind == "tool_use":
                state = part["state"]
                calls.append(state.get("input", {}).get("command", ""))
                outputs.append(state.get("output", ""))
            if kind == "text":
                answer = part["text"]
            if kind == "step_finish":
                for key, value in part.get("tokens", {}).items():
                    if isinstance(value, int):
                        usage[key] = usage.get(key, 0) + value
    required = (("log", "LOSS", "108", "82", "24.07", "TestCurrency", "TestDiscount",
                 "round half to even", "expected CAD", "coupon expired"),
                ("pairs", "PASS", "108", "30", "72.22"))
    lines = [line for line in answer.splitlines() if line.strip()]
    checks = {
        "commands": len(calls) == 2 and all(cmd in call for cmd, call in zip(COMMANDS, calls)),
        "observed": len(outputs) == 2 and all(f"108 -> {count}" in out
                                             for count, out in zip((82, 30), outputs)),
        "answer": len(lines) == 2 and all(all(word.lower() in line.lower() for word in words)
                                         for line, words in zip(lines, required)),
    }
    return checks, usage, answer, outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=["codex", "claude", "opencode"])
    parser.add_argument("--stdin", action="store_true",
                        help="pipe both real reports to Codex instead of asking it to run a shell")
    parser.add_argument("--debug", action="store_true", help="show limited output locally")
    args = parser.parse_args()
    if args.stdin and args.agent != "codex":
        parser.error("--stdin requires codex")
    env = dict(os.environ)
    command = invocation(args.agent, env)
    with tempfile.TemporaryDirectory(prefix="failrecall-agent-") as root:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        package = Path(__file__).resolve().parents[1] / "failrecall"
        target = Path(root) / "failrecall"
        target.mkdir()
        for src in [*package.glob("*.py"), package / "go.json"]:
            shutil.copyfile(src, target / src.name)
        reports = []
        for cmd, code in zip(COMMANDS, (1, 0)):
            check = subprocess.run(cmd.split(), cwd=root, capture_output=True, timeout=60)
            if check.returncode != code:
                raise SystemExit("Local control failed. Check python and the tokens extra.")
            reports.append(check.stdout)
        if args.stdin:
            command[-1] = "-"
            instruction = ("Read these two FailRecall reports only. Use no tools or commands. "
                           "Return exactly two lines, one per case. Include the case label, "
                           "PASS or LOSS, raw and filtered token counts, savings percentage, "
                           "and every missing name and exact missing message if any.\n")
            data = {"input": instruction.encode() + b"\n".join(reports)}
        else:
            data = {"stdin": subprocess.DEVNULL}
        result = subprocess.run(command, cwd=root, env=env, capture_output=True,
                                timeout=240, **data)
    events = [json.loads(line) for line in result.stdout.decode("utf-8", "replace").splitlines()
              if line.startswith("{")]
    checks, usage, answer, outputs = observe(args.agent, events)
    if args.stdin:
        checks = {"reports_piped": len(reports) == 2, "answer": checks["answer"]}
    passed = result.returncode == 0 and all(checks.values())
    print(json.dumps(dict(agent=args.agent, passed=passed, **checks, usage=usage)))
    if not passed and args.debug:
        print(answer[:500], [out[:150] for out in outputs], file=sys.stderr)
        print(result.stderr.decode("utf-8", "replace")[-300:], file=sys.stderr)
    return int(not passed)


if __name__ == "__main__":
    sys.exit(main())
