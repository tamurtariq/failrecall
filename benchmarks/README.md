# Reproduce the output comparison

Recorded on Windows x64 on 28 December 2026 with Python 3.14.4, pytest 8.4.2, Node 24.15.0, Go 1.27.5 and [RTK OSS v1.4.0](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0). The Windows OSS archive SHA-256 was `21b784caca5ade58b7db59ef91cd57d6ba453fe16f4416d47351526b0f65ae37`. No global hooks were installed. No agent transcripts or production logs are included.

| Report | Run from the repository root |
| --- | --- |
| [Raw control](raw.json) | `python -m failrecall bench --json` |
| [Last five lines](tail.json) | `python -m failrecall bench --json --tail 5` |
| [RTK log filter](rtk.json) | `python -m failrecall bench --json --filter rtk log` |
| [RTK Go wrapper](rtk-go.json) | `python -m failrecall bench --runner go --json --wrapper rtk` |

Each command generates new fixtures and observes a fresh raw control. A missing baseline marker or unexpectedly successful raw command invalidates the comparison. The raw mode compares a control with itself. Each retained name and diagnostic counts once per case. A case is intact only when every expected marker survives and any measured exit codes match. The reports include marker losses, counts and byte sizes without full logs.

The stdin filter and tail modes leave both exit fields null. Their processing status cannot substitute for the test command's exit code. The wrapper is a separate rerun prefixed by RTK. The subprocess stream combines stdout and stderr, so the suite measures whether text written on stderr survives, without measuring which channel delivered it.

These results describe small synthetic cases on one machine. Output sizes can change with timings and tool versions. A second RTK log pass retained the same counts with a different byte total. Inspect [the fixture generators](../failrecall/fixtures.py) before generalizing to other workloads. No language model participated in scoring.
