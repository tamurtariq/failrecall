# What did the shorter logs leave out?

Windows x64 · 28 December 2026 · Python 3.14.4 · pytest 8.4.2 · Go 1.27.5 · Node 24.15.0 · [RTK OSS 1.4.0](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0) · tiktoken 0.14.0

## Four failures in 30 tokens

We saved the output of plain `go test` on the [multiple-failure fixture](../../failrecall/fixtures.py) and ran `rtk log full.txt` on the resulting file. This reproduces the behavior in [RTK #5570](https://github.com/rtk-ai/rtk/issues/5570) with independent test names. The generic summary classified 11 lines as other and showed only the first three. It lost TestCurrency, TestDiscount and three messages. A second example retains each name with the message on the following line, omitting location and timing metadata. This is a hand-constructed control specific to the fixture.

| [Recorded text](../../failrecall/go.json) | o200k_base tokens | Reduction | Test names | Messages |
| --- | ---: | ---: | ---: | ---: |
| Plain Go output | 108 | 0% | 4/4 | 4/4 |
| Generic log summary | 82 | 24.07% | 2/4 | 1/4 |
| Name/message pairs | 30 | 72.22% | 4/4 | 4/4 |

Run `failrecall demo --case log --tokens` and `failrecall demo --case pairs --tokens` to replay this exact comparison without installing Go or RTK. These are saved log comparisons. The original test exited 1. Neither summary represents a rerun of the tests.

## Live commands

| Report | Raw → filtered tokens | Reduction | Intact cases | Names | Messages |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Last five lines](tail.json) | 4,864 → 468 | 90.38% | 5/12 | 11/21 | 13/27 |
| [RTK log via stdin](rtk.json) | 4,893 → 1,091 | 77.70% | 5/12 | 13/21 | 20/27 |
| [RTK log repeat](rtk-repeat.json) | 4,229 → 1,100 | 73.99% | 6/12 | 14/21 | 20/27 |
| [RTK Go wrapper](go.json) | 769 → 303 | 60.60% | 3/4 | 7/7 | 8/9 |

~~~shell
python -m pip install ".[tokens]" pytest==8.4.2
failrecall bench --tokens --json --tail 5
failrecall bench --tokens --json --filter rtk log
failrecall bench --runner go --tokens --json --wrapper rtk
~~~

Each command runs fresh synthetic controls in temporary directories. The two stdin runs had different Node log lengths and different surviving pytest names. Use each row's own baseline. The verbose Go benchmark includes RUN lines, unlike the plain Go file example. Exit 1 is expected when evidence disappears.

### A missing stderr message

The live wrapper kept all four failing exit codes. In the stderr case the raw output includes `storage quota exceeded` before `upload rejected`. Only the latter appeared inline after wrapping. A pointer to another log does not count as inline evidence. For a minimal reproduction, put this in cart_test.go in a disposable Go module and compare `go test -count=1 -v .` with `rtk go test -count=1 -v .`.

~~~go
package cart

import (
    "fmt"
    "os"
    "testing"
)

func TestUpload(t *testing.T) {
    fmt.Fprintln(os.Stderr, "storage quota exceeded")
    t.Fatal("upload rejected")
}
~~~

## Counting method

Each log is decoded as UTF-8 with invalid bytes replaced. The counter uses ordinary text encoding before stripping color or normalizing line endings. Each case contributes its own token counts. Savings equal 100 times the difference in total counts divided by total raw tokens. Negative values mean growth. Stdin filters receive combined stdout and stderr. Only live command wrappers are checked against the test process exit code.

These are log payload counts. No system prompts, tool envelopes, cache reads, reasoning, generated replies or provider prices are included. [Agent tests](../agents.md) measure a separate question.
