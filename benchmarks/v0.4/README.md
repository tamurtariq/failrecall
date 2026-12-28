# FailRecall v0.4 on six upstream regressions

**FailRecall saved 6,364 of 9,975 log tokens (63.8%)** while preserving all 28 checked failure names and 49 diagnostic occurrences in this sample. [RTK OSS](https://github.com/rtk-ai/rtk) 1.4.0 saved 9,164 (91.9%) with its command wrappers. Both tools kept all checked Python and Go evidence. On these two Node TAP reports, `rtk test` returned footer counts and a recall pointer. The additional retrieval step was outside the test.

The largest report contributed 84% of raw tokens. Excluding it, FailRecall reduced the other five from 1,581 to 1,058 (33.1%). We used these reports to improve Go and nested TAP handling. They are a development set, not a held-out estimate of typical savings.

## What each wrapper returned

Each link points to the upstream fix. Counts use tiktoken `o200k_base`. The last two columns count names and diagnostics respectively. A nested TAP parent can itself have a failure line.

| Upstream fix and case | Raw | FailRecall run | RTK wrapper | FailRecall kept | RTK kept |
| --- | ---: | ---: | ---: | ---: | ---: |
| [more-itertools · bucket](https://github.com/more-itertools/more-itertools/commit/67fcf640477c78605580f5ee703a54c73c1e7a8a) | 148 | 123 | 119 | 1 / 1 | 1 / 1 |
| [more-itertools · exceptions](https://github.com/more-itertools/more-itertools/commit/def2dabea858b6ecb84ee0c52e6e07929f2c409c) | 627 | 567 | 303 | 4 / 4 | 4 / 4 |
| [go-humanize · bytes](https://github.com/dustin/go-humanize/commit/71f653b2f435ca3898cffe7097697aa59227a87e) | 333 | 153 | 183 | 1 / 4 | 1 / 4 |
| [go-humanize · micro](https://github.com/dustin/go-humanize/commit/d02cffb61101b0ade0441980df6caac451df52a5) | 171 | 62 | 92 | 1 / 2 | 1 / 2 |
| [fastify-plugin · plugin name](https://github.com/fastify/fastify-plugin/commit/7ba9af53e3c400588e844f9f2e497a9b069759cc) | 302 | 153 | 56 | 1 / 3 | 0 / 0 |
| [fast-content-type-parse · media types](https://github.com/fastify/fast-content-type-parse/commit/3bd7cfe2bf1efcd4a466270878e05c22ff685706) | 8,394 | 2,553 | 58 | 20 / 35 | 0 / 0 |
| **All six** | **9,975** | **3,611** | **811** | **28 / 49** | **7 / 11** |

We ran selected upstream tests first at the fixed revision (exit 0), then with only the affected implementation file restored from the parent commit (exit 1). The same tests ran through `failrecall run --` and through `rtk pytest`, `rtk go test` or `rtk test node --test`. All twelve wrapper runs exited 1. Runtime and recall IDs can vary across executions.

## Filtering the same bytes

We also replayed a single capture per case through each stdin filter after normalizing CRLF and temporary directory paths. We stripped RTK's hook installation notice. [Results JSON](results.json) includes both the wrapper and replay measurements.

| Filter | Tokens returned | Names | Diagnostics |
| --- | ---: | ---: | ---: |
| v0.3 compress | 9,635 | 28/28 | 49/49 |
| v0.4 compress | 3,611 | 28/28 | 49/49 |
| RTK log | 804 | 4/28 | 9/49 |
| RTK pipe with pytest or go-test, four reports only | 1,013 of 1,279 | 7/7 | 11/11 |

The [scorer](../../tests/upstream.py) counts literal occurrences up to their raw multiplicity. It normalizes pytest class separators, checks exception or error messages, Go diagnostics and selected TAP assertion values. A substring can occur elsewhere. This check cannot establish attribution, trace completeness or correct fixes.

## Direct agent input

We sent six sections in one request for each condition, once per CLI. The prompt asked for the first failing name and a short reason per section without tools or retrieval. All three agents repeated the expected first name in 6/6 raw and FailRecall sections and 4/6 RTK sections. We scored names only. RTK recall IDs were masked in the prompts.

| CLI | Raw | FailRecall | RTK wrappers | FailRecall vs raw |
| --- | ---: | ---: | ---: | ---: |
| Claude Code 2.1.316 | 22,048 | 11,917 | 7,500 | 45.95% |
| Codex CLI 0.180.0 | 25,714 | 19,350 | 16,508 | 24.75% |
| OpenCode 2.4.2 | 11,889 | 5,523 | 2,681 | 53.55% |

[CLI usage records](agents.json) include system context and cached input. We used configured defaults for Claude Code and Codex and `openai/gpt-6-sol` in OpenCode. These nine stdin calls measure single-turn input. They do not estimate billing, hook overhead or full debugging sessions. [Separate live command tests](../../INTEGRATIONS.md) passed in Claude Code and OpenCode. The Codex shell was unavailable on this Windows host.

## Reproduce

We used Windows, Python 3.14.4, pytest 8.4.2, tiktoken 0.14.0, Node 24.15 and Go 1.27.5. Install RTK 1.4.0 on PATH. Use a disposable environment you trust to execute upstream code. From this checkout with a virtual environment active, run these commands.

~~~shell
python -m pip install ".[tokens]" pytest==8.4.2 tiktoken==0.14.0
git clone https://github.com/more-itertools/more-itertools ../repos/more-itertools
git clone https://github.com/dustin/go-humanize ../repos/go-humanize
git clone https://github.com/fastify/fastify-plugin ../repos/fastify-plugin
git clone https://github.com/fastify/fast-content-type-parse ../repos/fast-content-type-parse
python -m tests.upstream ../repos ../captures
~~~

Add `--baseline PATH_TO_V03_EXECUTABLE` to include [v0.3](https://github.com/tamurtariq/failrecall/releases/tag/v0.3.0) installed in a separate environment. See [the harness](../../tests/upstream.py) for exact commands and sources. The captures remain local. Before the optional live comparison, inspect them for sensitive data. The following commands send logs to your configured providers and use quota. Set `FAILRECALL_MODEL` to select an OpenCode model.

~~~shell
python -m tests.upstream_live claude ../captures raw failrecall-run rtk-native
python -m tests.upstream_live codex ../captures failrecall-run rtk-native raw
python -m tests.upstream_live opencode ../captures rtk-native raw failrecall-run
~~~
