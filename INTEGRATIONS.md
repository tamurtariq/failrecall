# Automatic test output compression

Install FailRecall from the [release wheel](https://github.com/tamurtariq/failrecall/releases/tag/v0.5.0) or run `python -m pip install .` in a checkout. Start the agent with that installation on PATH. From the root of a **trusted project**, choose one command for each agent you use.

**Upgrading OpenCode** · Remove the project plugin with the previous version before upgrading, then install it again. The installer refuses to overwrite a different plugin. Claude Code and Codex use the executable on PATH. Review the expanded match list before upgrading.

| Agent | Install | File in this project | v0.4 Node verification on Windows |
| --- | --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/hooks) 2.1.316 | `failrecall integrate install claude` | `.claude/settings.local.json` | Live command passed |
| [Codex CLI](https://learn.chatgpt.com/docs/hooks) 0.180.0 | `failrecall integrate install codex` | `.codex/hooks.json` | Offline contract passed, live shell blocked |
| [OpenCode](https://opencode.ai/docs/plugins/) 2.4.2 | `failrecall integrate install opencode` | `.opencode/plugins/failrecall.js` | Live command passed |

Review the file and restart your agent. Check the project trust prompt. For Codex, inspect and approve the hook through `/hooks`. For OpenCode, use the [v2 plugin API](https://opencode.ai/docs/build/plugins). Avoid committing local settings accidentally.

Ask the agent to run a plain failing test such as `node --test --test-reporter=tap example.test.js`. The adapter changes the requested command to `failrecall run -- node --test --test-reporter=tap example.test.js`. The agent runs it. FailRecall buffers stdout and stderr together, filters recognized failure reports and returns the test process status. Unknown formats pass through. Use explicit TAP output for Node, as the default reporter may differ.

## Scope and trust

- Supported prefixes are `pytest`, `python -m pytest`, `python3 -m pytest`, `go test`, `node --test` and `cargo test`. On POSIX the matcher also supports `jest`, `vitest run` and exactly `mvn test`. Windows skips these three to avoid shell shims. Use `failrecall compress report.log` for saved output on any platform.
- The matcher accepts simple ASCII arguments separated by spaces. It skips quotes, pipes, redirects, globs, expansions, compound commands, already wrapped commands and selected interactive or alternate output flags. See the [matcher](failrecall/integration.py) for exact rules. Shell aliases and functions may resolve differently when wrapped.
- Claude Code and Codex get a Bash PreToolUse hook. Claude receives updated input without a permission decision. **Codex requires an allow decision with the rewritten input.** The adapter emits it only for matching commands. It never registers a PermissionRequest hook. OpenCode uses the before-execution hook for shell and bash.
- Review command-specific permission rules before enabling. A wrapper changes the command prefix. Do not grant blanket approval to `failrecall run` or use the matcher as a security boundary. Tests and plugins can execute code. Use manual compression if your policies require the original command or if another hook rewrites the same commands.
- No global settings are changed. Installation preserves unrelated JSON settings but can reformat them. The installer refuses duplicate keys, conflicting hook entries and modified plugin files. Remove an older plugin before switching package versions. No agent instructions or model calls are required for compression.

## Inspect or undo

~~~shell
failrecall integrate status claude
failrecall integrate remove claude
~~~

Replace `claude` with `codex` or `opencode` as needed. Status checks the local file only. Restart the agent after removal. To suspend rewriting, start the agent with `FAILRECALL_DISABLE=1` in its environment. Remove integrations before uninstalling the executable.

## How we tested

From a checkout with the package installed and Node 24 available, run `python -m tests.hook_contract`. It verifies project installation, hook responses, failure status, compressed evidence and removal offline. It syntax-checks the OpenCode module. CI runs this on Windows and Linux.

The optional live smoke tests below use provider quota. Each creates a disposable Git project, installs one integration and asks the agent to run only a plain Node TAP command. The output must show the test name, the failure and the omission of 30 progress lines. A Windows runtime provisioning error prevented the Codex shell from starting here. Its live integration remains unverified.

~~~shell
python -m tests.hook_smoke claude
python -m tests.hook_smoke codex
python -m tests.hook_smoke opencode
~~~

The [real repository measurements](benchmarks/v0.4/README.md) test the context used when the same logs are sent to each CLI separately from these smoke tests.
