# FailRecall

**Does your coding agent still see what failed after you shorten test output?**

[![Regression tests](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml/badge.svg)](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356b98)](pyproject.toml)
[![MIT](https://img.shields.io/badge/License-MIT-298467)](LICENSE)

FailRecall compares a full test log with what a filter or command wrapper returns. It measures token savings, lists missing test names and diagnostics, checks exit codes when available and can fail CI when evidence disappears. The base CLI runs on Python 3.11+ without dependencies or model calls.

![FailRecall checks two summaries of the same Go log. The 82-token summary loses two tests. The 30-token summary keeps all four names and messages.](docs/demo.gif)

In this recorded example, the same **108-token Go log** becomes an 82-token RTK summary or 30 tokens of name/message pairs. Only the pairs keep all eight required markers. The demo compares saved examples. FailRecall scores them and does not generate the summaries.

[Direct agent tests](benchmarks/agents.md) · [Token benchmark](benchmarks/v0.2/README.md) · [Download the wheel](https://github.com/tamurtariq/failrecall/releases)

## Try the example

~~~shell
git clone https://github.com/tamurtariq/failrecall.git
cd failrecall
python -m pip install ".[tokens]"
failrecall demo --case log --tokens
failrecall demo --case pairs --tokens
~~~

Run these individually in a virtual environment. The first example exits **1** for lost evidence. The second exits **0**. Without installing anything, try `python -m failrecall demo` for a changed exit code.

Use `--tokens` for the o200k_base encoding or `--tokens cl100k_base` for an alternative. The optional tiktoken library downloads a vocabulary on first use. Log text stays local during counting. The percentages describe log text only. Each agent has its own tokenizer, instructions, tool overhead and caching.

## Check your own logs

Use exact test names and important message fragments from a known failing run. Repeat either flag to check more evidence. Omit both exit flags when only logs are available.

~~~shell
python -m failrecall compare full.log agent.log --test TestTax --diagnostic "expected CAD" --raw-exit 1 --filtered-exit 1 --json
~~~

| Exit | Meaning |
| --- | --- |
| 0 | All declared markers survived and supplied exit codes match. |
| 1 | A marker disappeared or an exit code changed. |
| 2 | Invalid input or failed control, including an expected marker missing from the original log. |

## Run real failures

Each suite runs in a temporary directory. Four cases per runner cover multiple failures, noisy output, stderr and multiline diagnostics. Use `--runner node`, `--runner go` or `--runner pytest` to select one. The full benchmark uses Node 24, Go 1.22+ and pytest. See [the test environment](benchmarks/README.md) for exact versions.

~~~shell
python -m failrecall bench --runner node
python -m failrecall bench --tail 5 --tokens
python -m failrecall bench --tokens --json --filter rtk log
python -m failrecall bench --runner go --tokens --json --wrapper rtk
~~~

Put `--filter` or `--wrapper` last. Everything following it belongs to the external program. A filter receives the combined log on stdin. A wrapper runs the actual test command again, so FailRecall can compare exit codes. Use only trusted local commands. [Security notes](SECURITY.md).

## What survived in the original v0.1 run?

| Mode | Cases intact | Test names kept | Diagnostics kept | Exit codes matched |
| --- | ---: | ---: | ---: | ---: |
| Raw controls | 12/12 | 21/21 | 27/27 | Same input |
| Last five lines | 5/12 | 11/21 | 13/27 | Unmeasured |
| RTK OSS 1.4.0, `rtk log` | 6/12 | 14/21 | 20/27 | Unmeasured |
| RTK OSS 1.4.0, live Go wrapper | 3/4 | 7/7 | 8/9 | 4/4 |

The Go wrapper preserved the exit code while losing the phrase `storage quota exceeded` in one case. The wrapper row covers only Go. [Inspect the JSON and reproduce the comparison](benchmarks/README.md).

**Limits.** Matching is case-sensitive and literal with word boundaries around each marker. ANSI color and CRLF line endings are normalized for matching only. Surviving text can appear in the wrong context. Passing this check does not establish model accuracy or cost savings.

[Contribute a failure case](CONTRIBUTING.md) · [Report an issue](https://github.com/tamurtariq/failrecall/issues/new/choose) · [MIT license](LICENSE)
