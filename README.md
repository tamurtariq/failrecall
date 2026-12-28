# FailRecall

**Does your coding agent still see what failed after you shorten test output?**

[![Regression tests](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml/badge.svg)](https://github.com/tamurtariq/failrecall/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356b98)](pyproject.toml)
[![MIT](https://img.shields.io/badge/License-MIT-298467)](LICENSE)

FailRecall compares a full test log with what a filter or command wrapper returns. It lists the missing test names and diagnostic messages, checks exit codes when available, and can fail CI when evidence disappears. Run it locally with Python 3.11 or newer. The scorer has no runtime dependencies or model calls.

~~~text
Case                 Tests   Details       Exit    Bytes kept   Result
checkout               1/2       1/2       1->0         56.5%   LOSS
  Missing tests      TestTax
  Missing details    expected CAD
~~~

## Try the example

~~~shell
git clone https://github.com/tamurtariq/failrecall.git
cd failrecall
python -m failrecall demo
~~~

The demo deliberately hides one failing test and changes the exit code. Expect exit **1**. For a `failrecall` command on your PATH, run `python -m pip install .` in an active virtual environment.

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
python -m failrecall bench --tail 5
python -m failrecall bench --json --filter rtk log
python -m failrecall bench --runner go --json --wrapper rtk
~~~

Put `--filter` or `--wrapper` last. Everything following it belongs to the external program. A filter receives the combined log on stdin. A wrapper runs the actual test command again, so FailRecall can compare exit codes. Use only trusted local commands. [Security notes](SECURITY.md).

## What survived in a local run?

| Mode | Cases intact | Test names kept | Diagnostics kept | Exit codes matched |
| --- | ---: | ---: | ---: | ---: |
| Raw controls | 12/12 | 21/21 | 27/27 | Same input |
| Last five lines | 5/12 | 11/21 | 13/27 | Unmeasured |
| RTK OSS 1.4.0, `rtk log` | 6/12 | 14/21 | 20/27 | Unmeasured |
| RTK OSS 1.4.0, live Go wrapper | 3/4 | 7/7 | 8/9 | 4/4 |

The Go wrapper preserved the exit code while losing the phrase `storage quota exceeded` in one case. The wrapper row covers only Go. [Inspect the JSON and reproduce the comparison](benchmarks/README.md).

**Limits.** Matching is case-sensitive and literal with word boundaries around the marker. ANSI color and CRLF line endings are normalized. The tool cannot tell whether the surviving text is accurate, appears in the correct context or would help a model fix the bug. Byte counts measure output size. Token cost and model performance remain unmeasured.

[Contribute a failure case](CONTRIBUTING.md) · [Report an issue](https://github.com/tamurtariq/failrecall/issues/new/choose) · [MIT license](LICENSE)
