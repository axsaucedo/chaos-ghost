# What the user sees

Scope: `fault_planter/__main__.py`, `fault_planter/reporting.py`, `fault_planter/record.py`, `fault_planter/drawing.py`, `fault_planter/look.json`

One command with no configuration file: `python3 -m fault_planter PROJECT [options]`. PROJECT is the top folder of a git repository or of a linked worktree. `--help` lists the options, and commands run with `/bin/sh -c` in the top folder of the copy. The default check is `make test`.

## The sample is fair to files and repeats with its seed

Faults are taken in rounds, one for each file and round, in an order that the seed decides. The run stops when the budget or the count is used. So one seed gives one order, and a longer budget only adds to it.

`--since REF` plants only in lines that differ from the merge base of REF and HEAD, uncommitted and untracked files included, and undoes no past fix.

Why: the number belongs to the sample, and two runs can only be compared when they drew the same one.

## The exit status has three values and no pass mark

- 0: every valid planted fault was caught.
- 1: at least one was missed or timed out.
- 2: a usage error, no valid fault, or a run that cannot be made or trusted. The reason is on standard error. Also a run that was interrupted: once a planted fault was tried, the report of those tried so far is printed with the note `interrupted after N of M places`, and one that the clean run after the last fault is missing.

Past bugs that go unnoticed do not change it.

## The report has one order, drawn or plain

Flaky and always failing checks, then `caught 57 of 77`, the other counts, the past bugs, each miss with its file, line, id and the line before and after, each past bug not noticed with its diff, the checks with what each caught, the notes, and the change since the last record with the same project and settings (`fault_planter/reporting.py`). The notes always say what the number does not show.

## The JSON holds everything

`--json` writes JSON on standard output and all else on standard error. Its fields are `summary`, `faults`, `past`, `checks` and `notes`, and `interrupted` when the run was, as `FIELDS` and `as_json` in `fault_planter/reporting.py` have them. `exit` in the summary equals the exit status. The text report shortens long lines and diffs, and the JSON does not.

## A harmless fault needs a committed reason

`.fault-planter/harmless.txt` in the project has one line for each: the id of the fault, a space, a reason. The file is read from the last commit, and with `--since REF` from the merge base. A harmless fault is not run and leaves the rate, and the report always shows how many there are. The id comes from the path, the text of the line and the change, and not from the line number.

Why: whoever writes a change must not be able to excuse its misses in the same change.

## The record lies outside the project

One JSON line is added for each run that ends with 0 or 1 (`fault_planter/record.py`), by default in `~/.local/state/fault-planter/record.jsonl`. A record path inside the project is an error. The line holds the commands and the names of `--env`, not their values.

Why: the working copy never changes.

## It is drawn only on a terminal

The progress goes to standard error and the report to standard output. Each is drawn only when its own stream is a terminal, `--json` is not given, `NO_COLOR` is not set and `TERM` is not `dumb`. Otherwise it is plain text without any escape of ours. Text from outside, such as code, commit subjects and output, can hold escapes: a terminal gets it without them in the plain form too (`say` in `fault_planter/drawing.py`), and a pipe gets it as it is. Drawing changes no word and no order.

- One live line at the bottom shows what runs, a bar of the time used and the count so far. Above it one line stays for each fault that is done. The live line is gone when the run ends, also after an error or a signal, and the cursor is shown again.
- The report starts with a box whose bars fill in 200 ms. Only then is the rest printed, so nothing that has scrolled away is drawn again. The other screen of the terminal is never used.
- No line is wider than the terminal, counted in columns.
- The colours and marks are in `fault_planter/drawing.py`: a turn from purple over blue to pink for what glows, green for caught, amber for missed and flaky, red for timed out, grey for text of less weight. In a pane of ph, a terminal multiplexer that sets `PH_PANE`, what glows has one flat purple that its shader lights.
- Where the locale is not UTF-8, the marks and lines are ASCII. A letter that the locale cannot show is replaced and never ends the run.

`make look` draws `fault_planter/look.json`, a recorded real run, without running anything.
