# ADR-001: how a run works

Status: accepted, 2026-12-24. The reasons are measured in `research/spikes/`.

One run copies the project once, runs its clean checks, then for each fault edits one line, runs the build and the checks, and puts the line back. It runs one command at a time, under `nice`.

## The copy

The project is copied with `shutil.copytree(symlinks=True)`, without `.git`, into a new box in the temporary folder. The box also holds HOME and TMPDIR. It is removed at the end and on Ctrl-C. The history comes from `git clone --no-hardlinks --no-checkout`, with `origin` removed, and the state as found is committed there. So uncommitted work is included, a linked worktree works, and no commit reaches the real repository. Our own git calls ignore the user's configuration and hooks.

A walk over content, mode and time of every entry, `.git` included, runs once before and once after. A difference ends with status 2 and lists the paths. It does not claim who changed them, since the user may have. The faults ran in the copy, so the report is printed all the same.

## Containment

Every command runs under `sandbox-exec`. It can write only in the box, reach only localhost, signal only what it started, and not read the real project. Without the last rule an editable install tests the original and every fault looks missed. Before planting, the tool tries a forbidden write and a forbidden read itself and stops if one works. Off macOS it stops, unless `--no-sandbox` is given, which warns that a fault can delete real files.

What stays open: services on localhost can be reached, a real database among them, and other files can be read, though nothing can leave.

Commands get PATH, LANG, HOME, TMPDIR, the places of pyenv, rustup and the Go module cache, `PYTHONDONTWRITEBYTECODE`, and what `--env` names. Nothing else is inherited. `--setup` runs once in the clean copy with the network open.

After every command the process group is ended, then every process whose working directory is in the box.

## The faults

Faults are edits to one line of a tracked file: operators, true and false, numbers, removed statements. One table has a row for Python, Go, Rust, JavaScript/TypeScript and C: file extensions, comment mark, what a removed statement becomes, statements to leave alone, default build command. Comments, Python docstrings, Go import lines, test files, and everything after `#[cfg(test)]` in Rust are left out. Files of other languages are counted as not planted in a note.

A path is a test when one of its parts, split at `/ . _ -`, is test, tests, testing, testdata, spec, specs, fixture(s), snapshot(s) or conftest. Folders that start with a dot, docs, example(s), benchmark(s), bench, perf and vendor are not source, and neither are `.min.js` files.

Build caches compare times, so a write waits until the whole second in which the last command ended is over. Two writes with no command between them need no wait. After each fault every source file that differs from the clean copy is put back the same way.

## The outcome of a fault

Every check command runs for every fault that builds, also after one has caught it.

- **invalid**: the build command, which also builds the tests, fails. It must pass on the clean copy. Without one, every failure counts as caught and a note says so.
- **timeout**: the check runs longer than 5 times the slowest clean run plus 10 seconds, and again with twice the limit.
- **caught**: a named check fails that failed in no clean run. If the output names no failing check at all, a non-zero exit is caught, "check unknown". If it names only flaky or always failing checks, it is missed.
- **missed**: everything else.
- **harmless**: marked so, see ADR-002. It is not run.

The rate is caught / (caught + missed).

## Naming checks, and flaky ones

Nine line patterns, one list for all runners, read every output. A name seen passing and failing counts as failing.

The clean project runs three times before the first fault and once after the last. A check that disagrees with itself is flaky. One that always fails is listed as failing. Neither ever counts as a catch. If the command fails on the clean project and no failing check can be named, the run stops with status 2. So it does when all that a passing command says is that make has nothing to do, because then no check ran: `make test` in a project with a folder named test does this.

While a check always fails or is flaky, a failure that the runner does not name cannot be told from it. A note says so. When no fault and no past bug is caught at all, a note asks the user to see whether the command can fail.

Three clean runs miss a check that fails 1 time in 4 almost every second time. So a fault that is caught runs again, unless one of the checks that caught it already has three confirmed catches. "Check unknown" always runs again. If the check passes this time it is flaky, and all earlier outcomes are worked out again without it. For "check unknown", a second run that passes makes the fault missed, with a note. If the runner names passing checks, a name that is missing from the second run was not reached, and says nothing.

## Past bugs

A fix is a non-merge commit whose subject has the word fix, fixes, fixed, fixing, bug, bugs, bugfix or hotfix, or whose message says that it fixes, closes or resolves an issue. Subjects that start with Revert, docs:, test:, ci:, chore:, build:, style: or refactor:, or that speak of typos, spelling, lint or docs, are left out. So are fixes that change only whitespace, comments or Python docstrings in the source.

Newest first, each is undone with `git diff --binary --full-index FIX^ FIX -- SOURCE | git apply -R --3way`. Tests stay as they are today. An undo that conflicts or changes nothing is skipped and counted. The outcome is worked out as for a planted fault.

Fixes that changed a test are counted apart from those that did not. A miss is called "not noticed" and shown with its diff. It is not called a hole, because many undone fixes bring no bug back. A shallow clone has no usable history, so this part is left out with a note.

## What the number does not say

It shows whether the checks react to a change, and not whether the expected answer is right. The report says so. It also says that the sample gives equal turns to each file and is not the project's rate, that small differences between two records are noise, and that a Python fault that fails only at run time counts as caught.
