# Proposed plan

Python standard library only, one package `fault_planter/` with a file each for faults, history, running and reporting. Under 2,500 lines with tests. `make test` runs `tests/` with unittest, `make holdout` runs `holdout/`.

## How it is checked

Checks start the real program on small real projects and read its output, its exit status and what is on disk. Each check class says where its answer comes from, and `make test` prints the count of each:

- **real program**: the example project's own checks run by hand on the same fault, git, sandbox-exec, the shell's exit status.
- **recorded**: the runner outputs in `research/spikes/samples/`, whose totals the runners print themselves, and the past fixes of public projects with a known answer from the history spike.
- **own rule**: seed, record, JSON names, exit status.

The standing trick for a real answer: take a fault that the tool reports, make the same edit by hand in a fresh copy, run the project's own `make test` there, and compare.

`examples/` holds tiny projects in Python, Go and C, each with a tested function, an untested one and a `make test`. Go is skipped, and counted as skipped, where it is not installed.

A second worker writes `holdout/` from the 12 intents and ADR-002, before the features exist, and does not see the code. The builder does not read it. The orchestrator runs it at each gate and tells the builder only which intent fails and how the program behaved.

## Phases

1. **Core.** Intents 1, 2, 3, 8, 12: copy, sandbox, witness, faults, outcome, report, JSON. Works when: the three examples give numbers that a hand-made edit confirms, for every fault. The holdout worker runs beside this phase.
2. **Which check, and flaky ones.** Intents 4 and 10. Works when: the recorded outputs give the runners' own totals, and an example with a check that fails by chance never gets a catch from it.
3. **Past bugs and branches.** Intents 5 and 6. Works when: fixes from pflag and toml with a known answer come out as the spike says, and `--since` plants only in lines that `git diff` names.
4. **Budget, harmless faults, record.** Intents 7, 9 and 11.
5. **Real use.** Runs on cram, go-humanize and heck. The planter runs on its own suite, and its misses are worked through. README. Report.

Phases 2 and 3 can run side by side, since they meet only in the runner. Everything else is one after another. At each gate the orchestrator runs `make lint test holdout` on the merged result.

## What makes us stop and change the design

- A hand-made edit and the tool disagree on an outcome.
- The real project changes during a run.
- A flaky check gets a catch in the example.
- Fewer than 25 of the 31 known past fixes would be noticed, judged on the ones replayed.
