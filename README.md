# FailRecall

**Shorten failing test logs for coding agents and check what survived.**

[![Regression tests](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml/badge.svg)](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356b98)](pyproject.toml)
[![MIT](https://img.shields.io/badge/License-MIT-298467)](LICENSE)

FailRecall compresses pytest, Go, Node TAP, Jest, Vitest, Cargo and Maven failure logs locally. It can automatically wrap test commands in Claude Code, Codex and OpenCode. The base CLI has no runtime dependencies, model calls or background service.

[Agent setup](INTEGRATIONS.md) · [Repair benchmark](benchmarks/v0.5/README.md) · [Download v0.5](https://github.com/tamurtariq/failrecall/releases/tag/v0.5.0)

**v0.5 results** · Six upstream logs shrank from 9,975 to 3,233 tokens (67.6%). In a separate two-bug repair trial, total OpenCode input fell 4.0%. All six attempts passed the selected tests, including RTK with recovery. [See what we measured](benchmarks/v0.5/README.md).

## Try it

Install from [the latest release](https://github.com/tamurtariq/failrecall/releases/latest) or from a checkout in a Python 3.11+ virtual environment.

~~~shell
git clone https://github.com/tamurtariq/failrecall.git
cd failrecall
python -m pip install ".[tokens]"
failrecall bench --runner node --compress --tokens
~~~

The benchmark creates failing test programs in temporary folders and checks their output. The example requires Node 24. The tokens extra is optional for ordinary compression.

## Automatic integration

From a trusted project root, choose the CLI you use. Install FailRecall on that agent’s PATH first.

~~~shell
failrecall integrate install claude
failrecall integrate install codex
failrecall integrate install opencode
~~~

Restart the agent and review the new hook or plugin. Codex requires approval through `/hooks`. Run `failrecall integrate status claude` to inspect project configuration or `failrecall integrate remove claude` to remove it. Substitute the corresponding agent name. [Supported commands, trust and test status](INTEGRATIONS.md).

## Manual commands

~~~shell
failrecall run -- python -m pytest -q --tb=short
failrecall run -- go test -v ./...
failrecall run -- node --test --test-reporter=tap
failrecall compress full.log > shorter.log
failrecall compress --keep "transaction 42" full.log
failrecall compress --mode compact full.log
failrecall run --mode standard -- cargo test
~~~

The default `auto` mode shares identical stack frames that appear at least three times in reports of 4,096 bytes or more. The first occurrence carries a label like `[frame 1]`. Later references point back to it. `standard` disables references and `compact` tries them at any size. The output must shrink in bytes. Use `--keep` to protect repeated text.

For example, the Go fixture that prints 100 progress lines becomes this output.

~~~text
FAIL TestManifest
read record 0
[... 98 sequential lines omitted ...]
read record 99
    cart_test.go:6: unknown manifest version
FAIL    example.invalid/cart
~~~

Use `run` for finite commands. It buffers combined stdout and stderr and returns the child status. On POSIX a signal maps to 128 plus its number. Use `compress` for files or stdin. A successful filter exits 0 even if the log describes failures. A shell pipeline can hide the original test status.

## Earlier v0.4 measurements

On [six upstream regressions across four repositories](benchmarks/v0.4/README.md), FailRecall reduced **9,975 → 3,611 log tokens** (63.8%) and kept all 28 checked failure names and 49 message occurrences. One nested Node report dominated the total. Excluding it, savings were 33.1%. RTK's runner-specific commands used 811 tokens overall, preserving the Python and Go markers. Its generic test wrapper showed only totals and a recall pointer for the two Node failures.

| Direct CLI input, six logs per request | Raw | FailRecall | RTK wrappers | FailRecall savings vs raw |
| --- | ---: | ---: | ---: | ---: |
| Claude Code | 22,048 | 11,917 | 7,500 | 45.95% |
| Codex CLI | 25,714 | 19,350 | 16,508 | 24.75% |
| OpenCode | 11,889 | 5,523 | 2,681 | 53.55% |

These are single-turn measurements including cached input. We passed each variant to the CLI over stdin and measured agent hook execution separately. Claude Code and OpenCode passed automatic command tests. Codex passed its offline contract. Windows shell provisioning blocked its live command test. No billing or multi-turn savings are inferred.

### Earlier synthetic comparison with v0.3

On [12 recorded synthetic failures](benchmarks/v0.3/README.md), FailRecall reduced 3,875 log tokens to **876** and retained all 21 expected names and 27 messages. RTK OSS 1.4.0's generic `rtk log` reduced the same inputs to 1,072 tokens and retained 14 names and 20 messages. Runner-specific results are reported separately.

| CLI | Mean input tokens, raw → FailRecall | Reduction | Complete answers, raw → FailRecall |
| --- | ---: | ---: | ---: |
| Claude Code | 11,793 → 7,846 | 33.47% | 24/24 → 24/24 |
| Codex CLI | 19,645 → 16,673 | 15.13% | 24/24 → 24/24 |
| OpenCode | 5,820 → 2,819 | 51.56% | 21/24 → 21/24 |

We sent all twelve logs in one request per CLI and condition, then repeated in reverse order. Counts include cached input. An answer is complete when it repeats every declared marker in that case. These are small, single-turn tests. Costs, multi-turn coding sessions and bug-fix accuracy remain unmeasured. [Inspect all 18 runs and the RTK comparison](benchmarks/v0.3/README.md#live-agent-results).

## What can be removed?

The compressor recognizes failure reports and removes repeated summaries, framework metadata, Node internal stack frames and some consecutive progress counters. It keeps unknown formats, invalid UTF-8, NUL-containing data and candidates that would not reduce byte size unchanged. Compression can discard useful context, and fewer bytes do not guarantee fewer tokens.

Repeat `--keep TEXT` before a path or before the `run` separator to preserve important substrings. A drop in occurrences triggers full-log fallback. An absent substring does not fail the command. Use `compare` to require specific evidence. Keep original logs when investigating failures.

## Audit saved logs

~~~shell
failrecall compare full.log shorter.log --test TestTax --diagnostic "expected CAD" --raw-exit 1 --filtered-exit 1 --tokens --json
~~~

Repeat either evidence flag. Omit both exit flags when only logs are available. Matching is case-sensitive with word boundaries. ANSI color and CRLF are normalized for matching. A marker can still occur in the wrong context.

| Audit exit | Meaning for compare, demo and bench |
| --- | --- |
| 0 | Every declared marker survived and supplied exit codes matched. |
| 1 | At least one marker disappeared or an exit code changed. |
| 2 | Invalid input or failed control, including a marker absent from the original. |

## Compare live filters

~~~shell
failrecall bench --tokens --compress
failrecall bench --tokens --json --filter rtk log
failrecall bench --tokens --runner go --wrapper rtk
failrecall bench --tokens --wrapper failrecall run --
~~~

Install pytest, Node 24 and Go 1.22+ for the full suite. Place `--filter` or `--wrapper` last. A filter receives merged logs on stdin. A wrapper runs the command again. Both inherit the environment. Use only trusted programs. [Security notes](SECURITY.md).

The optional `--tokens` flag counts o200k_base tokens. Use `--tokens cl100k_base` for an alternative. The first use downloads the vocabulary. Log text stays local during counting.

<details>
<summary>Watch the v0.2 evidence checker compare two saved summaries</summary>

![An 82-token summary loses two tests. A 30-token hand-written example keeps four names and messages.](docs/demo.gif)

These are [saved examples](benchmarks/v0.2/README.md). The 30-token example was written by hand. To try them, run `failrecall demo --case log --tokens` and `failrecall demo --case pairs --tokens`.

</details>

[Contribute a failure case](CONTRIBUTING.md) · [Report an issue](https://github.com/tamurtariq/failrecall/issues/new/choose) · [MIT license](LICENSE)
