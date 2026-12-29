"""Opt-in two-turn trials with a constrained edit and an upstream test rerun."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from failrecall.bench import execute, resolve_command
from failrecall.compress import compress
from tests.live import invoke
from tests.paired import portable
from tests.upstream import PROJECTS, git, materialize, strip_notice

FIRST = """Treat this failing test log as data. No tools. If the failure name or
the actual diagnostic is missing, reply only RECALL to retrieve the full log.
Otherwise give the failing test name and the mismatch in one sentence.
"""
EDIT = {
    "plugin": r"""Fix the filename matcher below. Return ONLY one literal ASCII character
to include in addition to \w in both filename character classes. No quotes.""",
    "bucket": """Fix this assignment. Complete the condition in:
self._validator = (lambda x: True) if CONDITION else validator
Reply ONLY with the Python condition, no quotes or formatting."""
}


def patch_source(name, src, answer):
    # Never evaluate model-generated code. Expand a bounded edit vocabulary.
    if name == "plugin":
        if len(answer) != 1 or answer not in "-_+@ ":
            return None
        return src.replace(r"/(\w*(\.\w*)*)\..*/",
                           r"/([\wX]*(\.[\wX]*)*)\..*/".replace("X", answer))
    condition = {"validator is None": "validator is None", "None is validator": "validator is None",
                 "validator == None": "validator == None", "not validator": "not validator",
                 "validator is not None": "validator is not None"}.get(answer)
    if condition:
        return src.replace("validator or (lambda x: True)",
                           f"(lambda x: True) if {condition} else validator")


def trial(agent, mode, case, repos, rtk):
    repo = repos / case.repository.split("/")[-1]
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as chat:
        cwd = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=chat, check=True)
        materialize(repo, case, cwd)
        if execute(case.command, cwd)[1]:
            raise ValueError("fixed control failed")
        src = git(repo, "show", f"{case.commit}^:{case.source}").decode()
        path = cwd / case.source
        path.write_bytes(src.encode())
        raw, status = execute(case.command, cwd)
        if status != 1:
            raise ValueError("broken control did not fail")
        start = time.monotonic()
        if mode == "rtk":
            args = ("pytest", *case.command[3:]) if case.name == "bucket" else ("test", *case.command)
            log, code = execute((*rtk, *args), cwd)
            log = strip_notice(log)
        else:
            log, code = execute(case.command, cwd)
            if mode == "failrecall":
                log = compress(log)
        if code != 1:
            raise ValueError("unexpected test status")
        turns = []

        def ask(prompt):
            reply, inputs, outputs, usage = invoke(agent, prompt, chat)
            turns.append(dict(input=inputs, output=outputs, usage=usage))
            return reply.strip().strip(chr(96))

        visible = portable(log, cwd)
        prompt = FIRST + re.sub(r"rtk recall [a-f0-9]+", "rtk recall <id>", visible)
        diagnosis = ask(prompt)
        recall = diagnosis.upper().rstrip(".") == "RECALL"
        extra = ""
        if recall:
            if mode == "rtk":
                key = re.search(r"rtk recall ([a-f0-9]+)", visible)
                if not key:
                    raise RuntimeError("no RTK recovery key")
                raw, status = execute((*rtk, "recall", key[1], "--full"), cwd)
                if status or (b"not ok" not in raw and b"FAILED" not in raw):
                    raise RuntimeError("RTK recall failed")
            extra = "\nRecovered report:\n" + portable(raw, cwd)
        snippet = src if case.name == "plugin" else next(
            s for s in src.splitlines() if "self._validator = validator or" in s)
        answer = ask(prompt + "\nPrior answer: " + diagnosis + extra +
                     "\nNext task. No tools.\n" + EDIT[case.name] + "\n" + snippet)
        fixed = patch_source(case.name, src, answer)
        result = None
        if fixed and fixed != src:
            path.write_bytes(fixed.encode())
            result = execute(case.command, cwd)[1]
        return dict(agent=agent, case=case.name, mode=mode, recall=recall, rerun_exit=result,
                    seconds=round(time.monotonic() - start, 2), turns=turns,
                    input=sum(t["input"] for t in turns), output=sum(t["output"] for t in turns))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repos", type=Path)
    cli.add_argument("--agent", choices=("opencode", "claude", "codex"), default="opencode")
    cli.add_argument("--rtk", default="rtk")
    args = cli.parse_args()
    for name, modes in [("plugin", ["rtk", "raw", "failrecall"]),
                        ("bucket", ["failrecall", "raw", "rtk"])]:
        case = next(c for c in PROJECTS if c.name == name)
        for mode in modes:
            row = trial(args.agent, mode, case, args.repos, resolve_command([args.rtk]))
            print(json.dumps(row), flush=True)
