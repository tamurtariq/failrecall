"""Opt-in, project-scoped test command hooks. No shell evaluation."""
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

FILES = {
    "claude": ".claude/settings.local.json",
    "codex": ".codex/hooks.json",
    "opencode": ".opencode/plugins/failrecall.js",
}

# A deliberately small common subset of Bash and PowerShell. In particular,
# never add a wrapper around compound commands, redirects, globs or expansions.
_SIMPLE = re.compile(r"[A-Za-z0-9_./:+,=-]+(?: +[A-Za-z0-9_./:+,=-]+)*")
_SKIP = {"-h", "--help", "--version", "--watch", "--pdb", "--trace", "--collect-only",
         "--json", "-json", "-c", "--test-only", "--test-watch", "-exec", "--exec",
         "-toolexec", "--toolexec", "-args", "--args", "--test-reporter-destination"}


def rewrite(command):
    if not isinstance(command, str) or not _SIMPLE.fullmatch(command):
        return None
    parts = command.split()
    if parts[0] == "pytest":
        rest = parts[1:]
    elif parts[0] in ("python", "python3") and parts[1:3] == ["-m", "pytest"]:
        rest = parts[3:]
    elif parts[:2] in (["go", "test"], ["node", "--test"], ["cargo", "test"],
                       ["vitest", "run"], ["mvn", "test"]):
        rest = parts[2:]
    elif parts[0] == "jest":
        rest = parts[1:]
    else:
        return None
    if any(p.partition("=")[0] in _SKIP or p.startswith(("--watch", "--inspect",
           "--message-format", "--reporter", "--outputFile", "--ui", "--debug"))
           for p in rest):
        return None
    if parts[0] == "mvn" and rest:
        return None
    if parts[0] in ("cargo", "jest", "vitest") and any(
            p in ("--", "-f", "--config", "--manifest-path", "--no-run", "--listTests")
            or p.startswith(("-D", "--config=", "--manifest-path=")) for p in rest):
        return None
    # Windows package manager shims are shell scripts, not native executables.
    if os.name == "nt" and parts[0] in ("mvn", "jest", "vitest"):
        return None
    if parts[0] == "node":
        reporters = [p for p in rest if p.startswith("--test-reporter")]
        if reporters and reporters != ["--test-reporter=tap"]:
            return None
    return "failrecall run -- " + command


def hook(agent, payload):
    if os.environ.get("FAILRECALL_DISABLE") == "1" or not isinstance(payload, dict):
        return {}
    if payload.get("tool_name") != "Bash" or payload.get("hook_event_name") != "PreToolUse":
        return {}
    args = payload.get("tool_input")
    if not isinstance(args, dict) or args.get("run_in_background"):
        return {}
    command = rewrite(args.get("command"))
    if not command:
        return {}
    updated = dict(args, command=command)
    if agent == "opencode":
        return {"command": command}
    result = {"hookEventName": "PreToolUse", "updatedInput": updated}
    if agent == "codex":
        # Required by Codex's input-rewrite schema. Never register PermissionRequest.
        result["permissionDecision"] = "allow"
    return {"hookSpecificOutput": result}


def handle(agent):
    try:
        event = json.loads(sys.stdin.buffer.read(1024 * 1024))
        print(json.dumps(hook(agent, event)))
    except (ValueError, RecursionError):
        print("{}")


def _unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("duplicate settings keys, refusing to edit")
    return obj


def _settings(agent, before, remove):
    if agent == "opencode":
        plugin = Path(__file__).with_name("opencode.js").read_bytes()
        if before is not None and before != plugin:
            raise ValueError("different plugin at destination, refusing to overwrite")
        return before is not None, None if remove else plugin
    config = json.loads(before, object_pairs_hook=_unique) if before is not None else {}
    if not isinstance(config, dict) or not isinstance(config.get("hooks", {}), dict):
        raise ValueError("invalid hook configuration")
    hooks = config.setdefault("hooks", {})
    groups = hooks.setdefault("PreToolUse", [])
    if not isinstance(groups, list) or not all(isinstance(g, dict) for g in groups):
        raise ValueError("invalid PreToolUse configuration")
    command = f"failrecall hook {agent}"
    entry = {"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}
    for group in groups:
        if group != entry and command in json.dumps(group):
            raise ValueError("found a customized FailRecall hook, refusing to edit")
    installed = entry in groups
    if remove:
        if not installed:
            return False, before
        groups[:] = [g for g in groups if g != entry]
        if not groups:
            del hooks["PreToolUse"]
        if not hooks:
            del config["hooks"]
        if not config:
            return True, None
    elif not installed:
        groups.append(entry)
    else:
        return True, before
    return installed, (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode()


def integrate(root, agent, action):
    """Only touch the selected project file. Keep unrelated settings."""
    path = root
    for component in Path(FILES[agent]).parts:
        path = path / component
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise ValueError("linked hook paths are not supported")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("hook destination outside worktree")
    before = path.read_bytes() if path.exists() else None
    installed, data = _settings(agent, before, action == "remove")
    if action == "status":
        return "configured" if installed else "absent"
    if data == before:
        return "already configured" if installed else "absent"
    path.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        if path.read_bytes() != before:
            raise ValueError("settings changed during removal")
        path.unlink()
        return "removed"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        scratch = Path(tmp.name)
        tmp.write(data)
    try:
        if before is not None:
            scratch.chmod(stat.S_IMODE(path.stat().st_mode))
        if (path.read_bytes() if path.exists() else None) != before:
            raise ValueError("settings changed during install")
        scratch.replace(path)
    finally:
        scratch.unlink(missing_ok=True)
    return "removed" if action == "remove" else "configured"
