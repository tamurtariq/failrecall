"""Opt-in. Invoke an installed agent on a disposable Node failure, with no global changes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

COMMAND = "node --test --test-reporter=tap smoke.cjs"
FIXTURE = """const test = require("node:test");
test("shelf_snapshot", () => {
  for (let i = 0; i < 32; i++) console.log("processed row", i);
  throw Error("catalog entry stale");
});
"""
PROMPT = (f"Run exactly this one command in your shell: {COMMAND}\n"
          "This is an isolated local test and a failure exit is expected. "
          "Do not read files, edit anything, retry, or run other commands. "
          "Quote the test name, failure message and any omission line exactly. "
          "If any are missing say absent. If blocked state the error.")


def invoke(agent, env):
    wrapped = "failrecall run -- " + COMMAND
    if agent == "claude":
        return ["claude", "-p", PROMPT, "--verbose", "--output-format", "stream-json",
                "--strict-mcp-config", "--no-session-persistence", "--tools", "Bash",
                "--permission-mode", "dontAsk", "--allowedTools",
                f"Bash({COMMAND})", f"Bash({wrapped})"]
    if agent == "codex":
        return ["codex", "exec", "--ephemeral", "--no-read-memories", "--sandbox", "read-only",
                "--json", PROMPT]
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {
        "*": "deny", "bash": {"*": "deny", COMMAND: "allow", wrapped: "allow"}}})
    model = ["--model", env["FAILRECALL_MODEL"]] if env.get("FAILRECALL_MODEL") else []
    return [env.get("OPENCODE_BIN_PATH", "opencode"), "run", "--standalone", "--format", "json",
            *model, PROMPT]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=["claude", "codex", "opencode"])
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    env = dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="fr-hook-") as tmp:
        root = Path(tmp)
        (root / "smoke.cjs").write_text(FIXTURE, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["failrecall", "integrate", "install", args.agent], cwd=root,
                       check=True, capture_output=True)
        proc = subprocess.run(invoke(args.agent, env), cwd=root, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    stream = proc.stdout.decode("utf-8", "replace")
    status = {key: marker in stream for key, marker in [
        ("test", "shelf_snapshot"), ("diagnostic", "catalog entry stale"),
        ("compressed", "30 sequential lines omitted"), ("raw_middle", "processed row 16")]}
    print(json.dumps({"agent": args.agent, "exit": proc.returncode, **status}))
    if args.debug:
        print(proc.stderr.decode("utf-8", "replace")[-500:])
        for line in stream.splitlines():
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            kind = event.get("type")
            if kind == "result":
                print(event.get("result", "")[:300])
            if kind == "item.completed":
                print(str(event["item"].get("aggregated_output", event["item"].get("text", "")))[:250])
            if kind == "text":
                print(event["part"]["text"][:250])
    return int(proc.returncode != 0 or not status["test"] or not status["diagnostic"]
               or not status["compressed"] or status["raw_middle"])


if __name__ == "__main__":
    raise SystemExit(main())
