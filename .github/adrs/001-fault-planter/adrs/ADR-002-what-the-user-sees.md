# ADR-002: what the user sees

Status: accepted, 2026-12-24.

One command, no configuration file: `python3 -m fault_planter PROJECT [options]`. PROJECT is the top folder of a git repository or of a linked worktree.

| Option | Meaning | Default |
|---|---|---|
| `--check CMD` | a check command, may be repeated | `make test` |
| `--build CMD` | builds the product and its tests | by language |
| `--setup CMD` | runs once in the clean copy, with network | none |
| `--env NAME=VALUE` | passed to every command, may be repeated | none |
| `--budget TIME` | `90s`, `30m` or `8h`, clean runs included | `10m` |
| `--count N` | at most N planted faults, 0 for none | no limit |
| `--past N` | at most N past fixes to undo, in up to a quarter of the budget, 0 for none | 10 |
| `--seed N` | repeats a sample | 1 |
| `--since REF` | plants only in lines changed since REF, and undoes no past fix | off |
| `--record FILE` | where the dated record goes | see below |
| `--json` | JSON on standard output, all else on standard error | off |
| `--no-sandbox` | runs without containment | off |

Commands run with `/bin/sh -c` in the top folder of the copy.

## The sample

Faults are taken in rounds, one per file and round, in an order that the seed decides. The run stops when the budget or the count is used. So one seed gives one order, and a longer budget only adds to it. If the clean runs alone use the budget, the run ends with status 2 and says what budget is needed.

`--since REF` compares the files as they are, uncommitted and untracked ones included, with the merge base of REF and HEAD. REF is resolved in the real repository, before the copy is made. A REF that does not exist, or a branch that changes no source line, ends with status 2 and says so. Everywhere else, too, a tracked file means one that git does not ignore, so new files count.

## Exit status

- 0: every valid planted fault was caught.
- 1: at least one was missed or timed out.
- 2: usage error, no valid fault, or a run that cannot be made or trusted. The reason is on standard error.

Past bugs that go unnoticed do not change it. With `--count 0` the status is 0 once at least one past fix was run, and past fixes may use the whole budget. There is no pass mark.

## The report

In this order: flaky and always failing checks; `caught 57 of 77`; the counts of invalid, timed out and harmless faults; past bugs, as `past bugs noticed: 5 of 6 with a test, 1 of 3 without`, or why there are none; each miss as `file:line` with its id, the line before and the line after; each past bug not noticed, with its diff; the checks with how many faults each caught, ending with those that caught none in this sample, at most 20 of each with the number of the others; the notes; the change since the last record with the same project and settings, with the old figure beside the new one.

## The JSON

```
summary   caught, missed, invalid, timeout, harmless, places, seed, exit
faults[]  id, file, line, before, after, outcome, checks[], commands[]
past[]    commit, subject, changed_test, outcome, checks[], commands[], diff
checks[]  name, command, state, caught
notes[]   strings
```

`outcome` is caught, missed, invalid, timeout or harmless, and for a past fix also skipped. A skipped fix counts in no total, and a fix that changes only whitespace or comments is not listed at all. `line` counts from 1. `before` and `after` are the whole line without the spaces around it. `checks[]` in a fault holds the names that caught it and is empty for "check unknown". `commands[]` holds the check commands that caught it. `state` is steady, flaky or failing. `places` counts the faults that could be planted. `exit` equals the exit status. `faults[]` stands in the order they ran.

With status 2 there may be no JSON. When the project changed during the run there is one, and `exit` is 2.

The text report shortens lines over 200 characters around the change and diffs over 40 lines. The JSON holds everything.

## Harmless faults

`.fault-planter/harmless.txt` in the project has one line for each: the fault's id, a space, a reason. `#` starts a comment. A line without a reason is an error, status 2. The file is read from the last commit, and with `--since REF` from the merge base. An edit made beside the change under test has no effect and is reported in a note. Without `--since` the tool cannot tell who committed a mark, and the note says that.

A harmless fault is not run and leaves the rate. The report always shows how many there are.

The id has no spaces. It comes from the path, the text of the line and the change, and not from the line number. Equal lines in one file get different ids.

## The record

One JSON line is added for each run that ends with 0 or 1: `date`, `project`, `commit`, `settings`, `summary`, `past` (noticed and total). It goes to `~/.local/state/fault-planter/record.jsonl`, outside the project, because the working copy never changes. A record path inside the project is an error.
