# FailRecall 0.3.0 vs RTK OSS 1.4.0

**Windows x64 · 28 December 2026** · Python 3.14.4 · pytest 8.4.2 · Node 24.15.0 · Go 1.27.5 · tiktoken 0.14.0

The benchmark runs real test programs on synthetic failures. For each runner we test four simultaneous failures, a long progress stream, a diagnostic on stderr and a multiline diagnostic. These are development fixtures, so the numbers describe these examples only.

## Same logs, two filters

| Input | Log tokens | Reduction | Test names | Messages | Intact cases |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Raw logs](raw.json) | 3,875 | — | 21/21 | 27/27 | 12/12 |
| [RTK log](rtk.json) | 1,072 | 72.34% | 14/21 | 20/27 | 6/12 |
| [FailRecall compress](failrecall.json) | 876 | 77.39% | 21/21 | 27/27 | 12/12 |

FailRecall used 196 fewer log tokens than RTK's generic filter (18.28%). The direction depends on the runner. RTK produced smaller Node output, at the cost of some expected evidence.

| Runner | Raw tokens | RTK tokens | FailRecall tokens | Intact with RTK | Intact with FailRecall |
| --- | ---: | ---: | ---: | ---: | ---: |
| pytest | 1,004 | 504 | 225 | 3/4 | 4/4 |
| Go verbose | 769 | 235 | 160 | 2/4 | 4/4 |
| Node TAP | 2,102 | 333 | 491 | 1/4 | 4/4 |

The three noisy cases account for 1,950 of the 3,875 input tokens. Excluding them, FailRecall used 691 of 1,925 tokens (64.10% reduction) and RTK used 827 (57.04%). Inspect [FailRecall scores](failrecall-scores.json) and [RTK scores](rtk-scores.json) for every missing marker.

### How we measured

[The capture script](../../tests/paired.py) runs each fixture once in a temporary directory. It verifies the failing status and checks that the declared evidence exists. It normalizes CRLF to LF and replaces machine-specific temporary roots with `<work>`. Both compressors see the same resulting bytes. Neither receives the expected marker list. We omit RTK's optional hook installation notice. The RTK comparison uses `rtk log` over stdin. Its ordering and selected lines can vary on reruns.

Token counts use ordinary text encoding with o200k_base. We sum counts over independent logs, then divide the difference by the raw total. ANSI and line-ending normalization for evidence matching is separate. Shortening a file says nothing about a shell pipeline's status.

### Dedicated RTK filters and actual process exits

* [RTK pipe with the pytest filter](pipe-pytest.json) kept all seven test names and eight of nine messages in 484 tokens. It lost the stderr detail `storage quota exceeded`.
* [RTK pipe with the go-test filter](pipe-go-test.json) returned the verbose Go inputs without token savings. This is plain text, not the Go JSON stream used by some tools.
* [RTK's native Go wrapper](go-wrapper.json) used 304 of 769 tokens, preserved all four failing exit codes and missed that same stderr detail. [FailRecall's Go wrapper](go-run.json) used 160 of 769 tokens and retained all evidence and exit codes.
* [FailRecall run on all 12 live commands](run.json) used 1,220 of 4,232 tokens (71.17% reduction). Timings and temporary path lengths vary, so compare it with its own raw baseline. All twelve original failing statuses survived.

## Live agent results

Each cell below shows the mean input token count per request. For each CLI, two rounds used the same task with raw logs, RTK output and FailRecall output. Each request included **all 12 logs**. Round two reversed the order. [The 18 measurements](agents.json) include usage, output and cache fields.

| CLI | Raw | RTK log | FailRecall | Saved vs raw | Saved vs RTK |
| --- | ---: | ---: | ---: | ---: | ---: |
| Claude Code 2.1.316 | 11,793 | 8,204 | 7,846 | 33.47% | 4.36% |
| Codex CLI 0.180.0 | 19,645 | 16,866 | 16,673 | 15.13% | 1.14% |
| OpenCode 2.4.2 | 5,820 | 3,015 | 2,819 | 51.56% | 6.50% |

The [runner](../../tests/live.py) sent the logs directly over stdin to signed-in CLIs in fresh Git directories. It requested no tools, file access or edits. This tests how the CLI interprets a log. It does not test autonomous choice of compressor, running a shell, or fixing a bug. Claude Code and Codex used their configured default models. OpenCode used openai/gpt-6-sol. An initial Codex run was discarded because the parser rejected a configuration warning. Codex reported three unrecognized settings. We left them unchanged and checked for a completed turn with no tools.

We include cached tokens in the input counts. Claude's count adds input, cache creation and cache read. Codex reports input inclusive of cached tokens. OpenCode's read and write counts were zero. Output token conventions differ, so savings refer to inputs only. Each agent adds its own instructions and context. Compare within rows. These figures cannot be converted directly into cost savings.

### Did the agent actually report the failures?

Each answer had one line per numbered log. We checked that line for every expected identifier and message belonging to the case. A complete answer contains all those markers. It can still contain extra text, incorrectly attribute messages or suggest an incorrect fix.

| Complete answers across two rounds | Raw | RTK log | FailRecall |
| --- | ---: | ---: | ---: |
| Claude Code | 24/24 | 9/24 | 24/24 |
| Codex CLI | 24/24 | 12/24 | 24/24 |
| OpenCode | 21/24 | 12/24 | 21/24 |

OpenCode omitted three messages in one raw request and three in one FailRecall request. The compressor kept those strings. Two repetitions are insufficient to establish reliability or general model performance.

## Reproduce

From the repository root, install the tokens extra and pytest in a virtual environment. Install [RTK OSS 1.4.0](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0) on PATH. Only the regeneration and live wrapper commands require the corresponding test runtimes.

~~~shell
python -m pip install ".[tokens]" pytest==8.4.2
python -m tests.paired replay --raw benchmarks/v0.3/raw.json
python -m tests.paired fresh
failrecall bench --runner go --tokens --json --wrapper rtk
failrecall bench --runner go --tokens --json --wrapper failrecall run --
failrecall bench --tokens --json --wrapper failrecall run --
~~~

The RTK Go wrapper example exits 1 if evidence is lost. See [the original runner definitions](../../failrecall/fixtures.py). Inspect the three input JSON files before sending them to a provider. Each mode below sends one real request and may use subscription quota or incur charges. Live agent checks are excluded from CI.

~~~shell
python -m tests.live claude raw failrecall rtk
python -m tests.live codex raw failrecall rtk
python -m tests.live opencode raw rtk failrecall
~~~

For the second round reverse the three modes on each line. Set FAILRECALL_MODEL to an available OpenCode model and OPENCODE_BIN_PATH to the native executable if using an npm shim.
