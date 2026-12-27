# Architecture

These files are the architecture as it is now, one per area, and the single source of truth. Read them first. A change that alters a decision edits its file in the same change, and git has the history. Where a file and the code disagree, the code wins and the file is fixed.

chaos-ghost plants small known faults in a copy of a project, runs the project's own checks on each, and counts how many they catch. The program is the Python package `fault_planter`. It uses the standard library only and runs on macOS.

| File | Covers |
|---|---|
| [run.md](run.md) | One run: the copy, the sandbox, the faults, how an outcome is judged, past bugs |
| [interface.md](interface.md) | What a user sees: the command, the sample, the exit status, the report, the JSON, the record, the look |
| [checks.md](checks.md) | How the program itself is checked, and what it may not depend on |

## What runs

One process, `python3 -m fault_planter PROJECT`, with no server, no configuration file and no database. It starts the project's own commands, one at a time, under `sandbox-exec` in a copy in the temporary folder. It keeps two things: the marks in `.fault-planter/harmless.txt` of the project, if somebody commits them, and one line for each run in `~/.local/state/fault-planter/record.jsonl`.

```mermaid
flowchart LR
    project[Your project, only read] -->|copied| copy
    project -->|lines and past fixes| finder[Fault finder]
    subgraph sandbox [Sandbox: writes only here, reaches only localhost]
        copy[Copy of the project] --> build[Build command]
        copy --> checks[Your own checks]
    end
    finder -->|one fault at a time| copy
    build -->|valid?| judge[Judge]
    checks -->|exit status and output| judge
    judge --> report[Report: terminal, plain or JSON]
    judge --> record[Record: one line a run]
```

## How to run it

`make` lists all commands. Nothing is installed.

```sh
make setup                               # look for Python 3.13, git and make
make look                                # draw a recorded run, in a few seconds
make run PROJECT=folder ARGS="--count 5" # plant faults in a project
make lint                                # standard library only, nothing forbidden
make test                                # the checks, five to ten minutes
make holdout                             # the checks written apart from the code
make pictures                            # draw the pictures of WALKTHROUGH.md again
make film                                # make the films in docs/ again
```

## Where things are

| Folder | What is in it |
|---|---|
| `fault_planter/` | the program. `__main__.py` is a run from top to bottom, in `main` and `measure` |
| `tests/` | the checks, and `tests/lint.py` |
| `holdout/` | checks by somebody who did not build the feature |
| `examples/` | one tiny project for each of Python, Go, Rust and C, which the checks plant faults in |
| `docs/` | the films, the pictures of the walkthrough and the scripts that draw them, the report and the decisions of the first build |
| `.github/adrs/` | the design record of the first build: research, measurements and the recorded outputs of test runners that `tests/test_names.py` reads |
