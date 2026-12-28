# Can a coding agent spot the missing evidence?

Windows x64 · FailRecall 0.2.0 · 28 December 2026

| Agent | Ran both commands in its own shell | Identified both outcomes and all missing markers |
| --- | --- | --- |
| Claude Code 2.1.316 | Yes | Yes |
| OpenCode 2.4.2 with openai/gpt-6-sol | Yes | Yes |
| Codex CLI 0.180.0 | Blocked by shell provisioning | Yes, with both command outputs piped to stdin |

The agents were asked to report the verdict, before and after token counts, percentage and missing names and messages. No expected values were included in the prompt. The [runner](../tests/agent.py) checks the two shell commands and token counts in their observed output, then looks for the required strings on two answer lines. In stdin mode the runner executes both commands itself and checks only the agent’s interpretation. No real project logs, session transcripts or account details are published.

The desktop and standalone Codex CLI attempts reported that the app runtime provisioning service was unavailable. The bundled 0.180.0-alpha.5.1 build also failed to launch a shell. No Codex shell success is claimed. The separate stdin test passed. Claude Code and Codex used the configured default models.

### What the examples test

1. `python -m failrecall demo --case log --tokens` returns 1. The 108 → 82 token summary loses TestCurrency and TestDiscount plus three messages, “round half to even”, “expected CAD” and “coupon expired”.
2. `python -m failrecall demo --case pairs --tokens` returns 0. The 108 → 30 token example retains every declared marker.

Each successful row represents one confirmed interpretation of these fixed reports. These checks do not measure how well agents find bugs without assistance or how much a session costs. [See the raw log measurements](v0.2/README.md).

### Usage reported by each successful invocation

| CLI | Selected fields from the CLI |
| --- | --- |
| Claude Code | input 4, cache creation 9,029, cache read 8,478, output 244 |
| OpenCode | step totals for input 2,585, output 137, reasoning 25 |
| Codex via stdin | input 16,241, cached input 11,392, output 88, reasoning output 11 |

Providers count cache and reasoning fields differently. These numbers cover both examples in a single request per CLI and can include substantial tool and system overhead. They exclude failed attempts. No per-agent savings are inferred from them.

### Reproduce on Windows

Install Python 3.11+, Git, the chosen CLI and the tokens extra. Use a signed-in CLI. Each invocation sends a real request to the selected provider and can use subscription quota or incur charges. These tests never run in CI. Only use debug output locally.

~~~powershell
python -m pip install ".[tokens]"
python tests/agent.py claude
python tests/agent.py codex
python tests/agent.py codex --stdin
$env:FAILRECALL_MODEL = "openai/gpt-6-sol"
python tests/agent.py opencode
~~~

If OpenCode is installed as an npm shim, set `OPENCODE_BIN_PATH` to its native executable. Choose a model available in your account. The runner copies just the FailRecall package and example data into a fresh temporary Git directory. Claude Code and OpenCode get command-specific shell allowlists. Codex uses its workspace sandbox with automatic approval review.
