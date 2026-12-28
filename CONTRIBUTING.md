# Contributing a regression case

Use a feature branch or fork and submit a pull request into main. Include the runner and version, the exact command and a minimal synthetic example that reproduces the problem. Avoid private logs.

## Local checks

Use Python 3.11 or newer, Node 24 and Go 1.22 or newer. Run in a fresh virtual environment.

~~~shell
python -m pip install ".[tokens]" pytest==8.4.2
python -m unittest discover -v
python tests/contract.py
python -m tests.hook_contract
failrecall bench --compress --tokens
failrecall bench --tokens --wrapper failrecall run --
~~~

The contract checks require raw controls to contain the declared evidence and a lossy filter to trigger exit 1. Invalid input must return 2. A new fixture should exercise a distinct failure mode. Update the expected counts with an explanation and include a test that would catch the regression.

Hook changes must preserve unrelated settings and skip compound commands. Run the offline contracts first. The optional live smoke tests and public project replays are documented in [the agent guide](INTEGRATIONS.md) and [benchmark notes](benchmarks/v0.4/README.md).

## Merge policy

Main accepts squash merges through pull requests only. Update your branch with main, resolve review threads and obtain approval from an eligible reviewer. A new reviewable push dismisses stale approvals. Changes to ownership, automation or packaging need code owner review. The mandatory **FailRecall CI** job depends on passing Linux and Windows runs. Only @tamurtariq can use GitHub's review exception on a pull request, including for code owner review. This lets the sole maintainer merge their own work after the checks pass. The exception is tied to the account and can also be used on contributor PRs. It never permits a direct push, a failing or outdated check, an unresolved review thread, a force push or deletion of main.

Tests from forks may require a maintainer to review and approve the workflow run. CI uses read-only repository access and never requires a model token or third-party log filter.
