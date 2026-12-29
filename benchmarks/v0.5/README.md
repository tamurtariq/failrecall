# Does a smaller test report make a repair cheaper?

We measured input tokens in two separate experiments. A six-log replay saved **67.6% of log tokens**. Two small, constrained debugging tasks saved **4.0% of total model input**. The repair tasks used the two smallest relevant Python and Node examples. Neither triggered the new stack sharing threshold. The experiments use different denominators and cannot predict billing.

## Two-turn repair trial

All six runs passed the upstream tests after one constrained edit. RTK recovered one full report. FailRecall used 47 fewer input tokens than RTK across both tasks, a difference too small to establish a winner.

| Pinned task | Raw input | FailRecall input | RTK input | Recovery | Selected tests after edit |
| --- | ---: | ---: | ---: | --- | --- |
| [fastify-plugin](https://github.com/fastify/fastify-plugin/commit/7ba9af53e3c400588e844f9f2e497a9b069759cc) | 4,547 | 4,250 | 4,330 | RTK once | All pass |
| [more-itertools](https://github.com/more-itertools/more-itertools/commit/67fcf640477c78605580f5ee703a54c73c1e7a8a) | 4,068 | 4,022 | 3,989 | None | All pass |
| **Input including cache** | **8,615** | **8,272** | **8,319** | | |
| **Output tokens** | **80** | **78** | **51** | | |
| **Wall time in seconds** | **43.05** | **51.03** | **56.33** | | |

[Per-turn usage and timings](repairs.json) · [Prompts and edit constraints](../../tests/repair.py)

1. Run the selected upstream tests on the fixed implementation and then on the parent implementation. Require exit 0 and 1 respectively. Keep the tests unchanged.
2. Present raw output, the local FailRecall filter, or the RTK OSS 1.4.0 wrapper output to OpenCode. Ask for a diagnosis or a request to recover the full log. For the Node run, RTK showed counts and a pointer. OpenCode requested recovery and the harness executed `rtk recall HASH --full`.
3. Send a second request with the first prompt, prior response, any recovered report and relevant source. The model supplies one character for a JavaScript filename pattern or one Python validator condition. The harness applies a bounded edit, then reruns the same tests. No arbitrary generated code is executed.

We used OpenCode with `openai/gpt-6-sol` on Windows, Python 3.14.4, pytest 8.4.2 and Node 24.15. Each task and condition ran once. The harness made two fresh tool-disabled CLI calls per trial, passing context explicitly. Input includes both calls, system context, cached reads and writes. Timings start after control checks and include command execution, model requests, recovery and test verification. No price estimates. This measures constrained repairs with an edit location supplied. Autonomous debugging, complete upstream suites, larger repairs and other models remain untested here.

## Six-report replay

We reprocessed the [v0.4 captures](../v0.4/README.md) with `o200k_base`. The same 28 failure names and 49 diagnostic occurrences survived both modes. Only the large nested TAP report benefited from shared frames, falling from 2,553 to 2,175 tokens. Excluding it, savings stayed at 33.1%. Reference labels preserve the first matching frame and point subsequent occurrences back to it. The scorer checks names and messages, not exact traceback fidelity.

| Reports | Raw | Standard | Auto | RTK wrappers from v0.4 |
| --- | ---: | ---: | ---: | ---: |
| Two pytest | 775 | 690 | 690 | 422 |
| Two Go | 504 | 215 | 215 | 275 |
| Two Node TAP | 8,696 | 2,706 | 2,328 | 114 |
| **Total** | **9,975** | **3,611** | **3,233** | **811** |

[Per-case results](replay.json). The RTK column is historical, before retrieval. Both Node reports required a lookup for failure details. The six reports were used for development. The two-turn trial above measured recovery independently.

## Reproduction

Use the [v0.4 setup and full repository clones](../v0.4/README.md#reproduce) with v0.5 installed. Run the following from the checkout. The second command uses model quota and sends public logs and source snippets to the selected provider. Set `FAILRECALL_MODEL=openai/gpt-6-sol` in the environment for the same OpenCode model. RTK must have recovery enabled.

~~~shell
python -m tests.upstream ../repos ../captures
python -m tests.repair ../repos --agent opencode
~~~

To compare modes on a captured log, use `failrecall compress --mode standard` and `failrecall compress --mode auto`, then `failrecall compare` with `--tokens`. Timings, IDs, paths and usage may differ.

## Additional reports

The [runner checks](../../tests/runners.py) create temporary failing suites. Each must shrink and preserve the failure name and diagnostic. These are format checks outside the token benchmark. Run with installed Cargo and Maven on Linux or with Jest 30.5.2 and Vitest 4.1.12 installed in a separate directory.

~~~shell
python -m tests.runners cargo maven
python -m tests.runners jest vitest --modules ../tools/node_modules
~~~
