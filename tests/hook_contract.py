"""Check the installed package without using any provider or changing real worktrees."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from tests.hook_smoke import COMMAND, FIXTURE


def run(root, *args, stdin=b"", status=0):
    proc = subprocess.run(args, input=stdin, capture_output=True, timeout=25, cwd=root,
                          env=dict(os.environ, FAILRECALL_DISABLE="0"))
    if proc.returncode != status:
        raise RuntimeError(f"{args}: expected {status}, got {proc.returncode}: {proc.stderr!r}")
    return proc.stdout


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "smoke.cjs").write_text(FIXTURE, encoding="utf-8")
        for agent, relative in (("claude", ".claude/settings.local.json"),
                                ("codex", ".codex/hooks.json"),
                                ("opencode", ".opencode/plugins/failrecall.js")):
            run(root, "failrecall", "integrate", "install", agent)
            path = root / relative
            if agent == "opencode":
                run(root, "node", "--input-type=module", "--check", stdin=path.read_bytes())
                cmd = ["failrecall", "hook", "opencode"]
            else:
                group, = json.loads(path.read_bytes())["hooks"]["PreToolUse"]
                cmd = group["hooks"][0]["command"].split()
                if cmd != ["failrecall", "hook", agent]:
                    raise RuntimeError("unexpected hook command")
            payload = dict(hook_event_name="PreToolUse", tool_name="Bash",
                           tool_input={"command": COMMAND})
            response = json.loads(run(root, *cmd, stdin=json.dumps(payload).encode()))
            updated = response if agent == "opencode" else response["hookSpecificOutput"]["updatedInput"]
            if updated["command"] != "failrecall run -- " + COMMAND:
                raise RuntimeError("unexpected command")
            out = run(root, *updated["command"].split(), status=1)
            if b"30 sequential lines omitted" not in out or b"catalog entry stale" not in out:
                raise RuntimeError("missing compressed failure")
            run(root, "failrecall", "integrate", "remove", agent)
            if path.exists():
                raise RuntimeError("hook not removed")
            print(f"{agent} command contract passed")


if __name__ == "__main__":
    main()
