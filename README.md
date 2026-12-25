# fault-planter

A tool that plants small known faults in a copy of your project, runs your own checks on each one, and counts how many they catch. Every fault they miss is listed with its file, its line and the change, so it is a precise piece of work: write the check that catches it, or delete the code.

It works with any check that is a command: `make test`, `go test ./...`, `pytest`, a linter. It also undoes bugs that your project has already fixed and sees whether today's checks would notice them.

## What the number means

**`caught 57 of 77` shows whether your checks react when the code changes. It does not show whether they expect the right answer.** A test that is strict about a wrong result catches faults and keeps the bug.

- Tests that copy today's output score high and lock today's bugs in. Look at the past bugs beside the number.
- The number belongs to the sample. Every file gets equal turns, so it is not the rate of the whole project, and small differences between two runs are noise.
- Some misses are harmless, because the change makes no difference. The tool cannot tell. In a trial on five projects about a third of the misses in product code were harmless.
- A past bug that goes unnoticed is not proof of a hole. Undoing an old fix often brings no bug back. Read the diff.
- There is no pass mark.

## Use it

`WALKTHROUGH.md` is a tour of every feature with pictures, on a throwaway project.

It needs macOS, Python 3.13, git and make, and nothing is installed. From this folder:

```sh
python3 -m fault_planter ~/code/shop                                      # make test, 10 minutes
python3 -m fault_planter ~/code/shop --check 'go test ./...' --budget 1h  # another command, more time
python3 -m fault_planter ~/code/shop --since main                         # only what this branch changed
python3 -m fault_planter ~/code/shop --count 0 --past 20                  # only past bugs
python3 -m fault_planter ~/code/shop --json                               # for a program or an agent
```

Faults are planted in Python, Go, Rust, JavaScript, TypeScript and C. Files in other languages are counted in a note. Failing checks are named for pytest, unittest, go test, cargo test, node, TAP and cram. For any other runner the result is per command.

On a terminal the progress and the report are drawn in colour, and `make look` shows how with a recorded run. In a pipe, with `--json` and with `NO_COLOR=1` there is only plain text.

Useful options:

- `--check CMD` may be given more than once, and the report says what each command caught.
- `--build CMD` builds the product **and its tests**. It tells a fault that does not build from one that is caught. Every language but JavaScript and TypeScript has a usual one.
- `--setup CMD` runs once before everything, with the network open, to fetch dependencies.
- `--env GOFLAGS=-v` or `--env PYTEST_ADDOPTS=-v` makes the runner name the checks that pass, so that the report can list those that never catch a fault.
- `--seed N` draws another sample. The same seed draws the same one.

`--help` lists them all. The exit status is 0 when every planted fault was caught, 1 when one was missed or ran too long, and 2 when the run could not be made or trusted.

## How long it takes

One run of your checks, times the faults, and more. The checks run three times before the first fault and once after the last. A fault that is missed costs one whole run. A fault that is caught is run a second time, until the check that caught it has three confirmed catches. So with checks that take a minute, the default budget of 10 minutes plants about four faults.

This tool's own checks take about five minutes on a busy laptop, because each of them starts a program that runs other checks. One fault costs about as much, and all of its thousand places would take days. The run ends at the budget and reports a fair sample, so give it less to run:

- Give `--check` a quick part of the checks, and let it stop at the first failure, as `pytest -x` does.
- Plant only what a branch changed, with `--since main`.
- Give each thing that can hang a time limit of its own in your checks. A fault that hangs is ended after five times a clean run, and tried once more with twice that, so it can cost fifteen clean runs.
- Raise `--budget` for a run at night.

## Mark a fault as harmless

Put its id and a reason in `.fault-planter/harmless.txt` in your project and commit it:

```
2f448d9178b5 at exactly ten both branches give the same text
```

The fault then leaves the rate, and the report shows how many there are. A mark that is not committed has no effect. With `--since` only marks from before the branch count, so whoever writes the change cannot excuse its misses.

## What it does to your machine

Your working copy is never written to. The tool compares every file before and after, and says so if something changed. Faulty code runs in a copy, in a macOS sandbox: it can write only there, reach only localhost, and not signal your other programs. It gets a short list of environment variables and none of your tokens, unless you pass one with `--env`.

Two things stay open. Faulty code can reach services on localhost, so stop a local database that you care about. And it can read other files, though it cannot send them anywhere. `--no-sandbox` takes all of this away.

The sandbox gives out no terminal, so a check that opens one of its own, with Python's `pty` for example, fails on the clean project. Leave it out with `--check`.

Each run adds a line to `~/.local/state/fault-planter/record.jsonl` and tells you what changed since the last run with the same settings. The line holds the commands, so do not write a secret into one.

## Work on it

`make` lists the targets. `make test` runs our checks and says how many get their answer from a real program, from recorded data, from a specification, or only from our own rule. `make holdout` runs checks written by somebody who did not see the code; read `holdout/README.md` before you open that folder.

An autonomous run built this repository. `RUN.md` is its brief, `STATUS.md` and `REPORT.md` say how it went, `DECISIONS.md` lists what was decided without the owner, and the design is in `.github/adrs/001-fault-planter/`.
