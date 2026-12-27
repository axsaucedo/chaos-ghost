# A run

Scope: `fault_planter/__main__.py`, `fault_planter/running.py`, `fault_planter/faults.py`, `fault_planter/naming.py`, `fault_planter/history.py`, `fault_planter/budget.py`

One run copies the project once, runs its clean checks, then for each fault edits one line, runs the build and the checks, and puts the line back. It runs one command at a time, under `nice`. `main` and `measure` in `fault_planter/__main__.py` are the whole of it.

## The project is copied, and the working copy never changes

The project is copied without `.git`, symlinks kept, into a new box in the temporary folder. The box also holds HOME and TMPDIR, and is removed at the end and on Ctrl-C. The history comes from a clone without hard links and without `origin`, and the state as found is committed there. So uncommitted work is included, a linked worktree works, and no commit reaches the real repository. The tool's own git calls ignore the user's configuration and hooks.

A walk over content, mode and time of every entry, `.git` included, runs before and after (`witness` in `fault_planter/running.py`). A difference ends with status 2 and lists the paths. The report is printed all the same, since the faults ran in the copy.

Why: a git worktree would change the source repository and lose uncommitted work.

## Every command runs in a sandbox

Every command runs under `sandbox-exec` with `PROFILE` in `fault_planter/running.py`. It can write only in the box, reach only localhost, signal only what it started, and not read the real project. Before planting, the tool tries a forbidden write and a forbidden read itself and stops if one works (`prove_sandbox`). Off macOS it stops, unless `--no-sandbox` is given.

Commands get a short list of variables (`commands_env`) and what `--env` names. Nothing else is inherited. `--setup` runs once in the clean copy with the network open. After every command the process group is ended, then every process whose working directory is in the box.

What stays open: services on localhost can be reached, and files outside the project can be read. No connection goes beyond localhost, but a proxy on localhost is a way out.

Why: a fault can turn a harmless line into one that deletes files. Without the rule against reading the real project, an editable install tests the original and every fault looks missed.

## A fault is an edit to one line, by rules on text

Faults change one line of a tracked file: operators, true and false, numbers, removed statements. `fault_planter/faults.py` has one table with a row for Python, Go, Rust, JavaScript and TypeScript, and C: file endings, comment mark, what a removed statement becomes, statements to leave alone, and the default build command. Comments, docstrings, import lines of Go, test files and Rust's test modules are left out. Files of other languages are counted in a note.

Build caches compare times, so a write waits until the whole second in which the last command ended is over. After each fault every source file that differs from the clean copy is put back the same way.

Why: no parser for each language. The build command says which edits are valid.

## The outcome of a fault

Every check command runs for every fault that builds, also after one has caught it.

- **invalid**: the build command, which also builds the tests, fails.
- **timeout**: the check runs longer than 5 times the slowest clean run plus 10 seconds, and again with twice that limit.
- **caught**: a named check fails that failed in no clean run. If the output names no failing check at all, a non-zero exit is caught, "check unknown". If it names only flaky or always failing checks, it is missed.
- **missed**: everything else.
- **harmless**: marked so in the project, and not run.

The rate is caught / (caught + missed).

## Checks are named from their output, and a flaky one never gets a catch

The patterns in `fault_planter/naming.py` read every output, one list for all runners: pytest, unittest, go test, cargo test, node, TAP and cram. A name seen passing and failing counts as failing.

The clean project runs three times before the first fault and once after the last. A check that disagrees with itself is flaky, and one that always fails is listed as failing. Neither counts as a catch. If the command fails on the clean project and no failing check can be named, the run stops with status 2. It also stops when all that a passing command says is that make has nothing to do, because then no check ran.

A fault that is caught runs again, unless one of the checks that caught it already has three confirmed catches. If the check passes the second time it is flaky, and all earlier outcomes are worked out again without it.

Why: three clean runs often miss a check that fails one time in four.

## Past bugs are fixes from the history, undone

A fix is a commit that is no merge and whose subject or message says that it fixes something (`fault_planter/history.py`). Newest first, each is undone in the copy with a reverse `git apply --3way` of its changes to source files. Tests stay as they are today. An undo that conflicts or changes nothing is skipped and counted. All undos are worked out before any command of the project runs.

Fixes that changed a test are counted apart from those that did not. A miss is called "not noticed" and shown with its diff, and it is not called a hole.

Why: many undone fixes bring no bug back, so the word must not claim more than the run shows.

## The budget ends the run

`--budget` counts the clean runs too (`fault_planter/budget.py`). Past fixes run before planted faults and use at most a quarter of it. If the clean runs alone use the budget, the run ends with status 2 and says what budget is needed.
