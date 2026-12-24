# Proposed ADRs

Two decisions carry version 1: how a run is made so that its number can be believed, and what the command looks like. Each choice below has its options in one line, with the trade-off, and the one we take.

## ADR-001: how a run works

**Copy.** `git worktree add` (changes the source), `git clone` (loses uncommitted work), or a plain copy with `shutil.copytree(symlinks=True)`. **The plain copy, without `.git`.** The history comes from `git clone --no-hardlinks --no-checkout` and is put beside it, and the state as found is committed there. This carries the whole history, works from a linked worktree, and lets no commit reach the real repository.

**Containment.** Trust the project, a container (heavy, not everywhere), or `sandbox-exec` (macOS only, tested). **`sandbox-exec`.** The tool tries one forbidden write itself before it plants anything, and refuses to go on if the write works. Off macOS it refuses, unless `--no-sandbox` is given.

**Environment.** Inherit all (leaks tokens to faulty code), or a short list. **A short list:** PATH, LANG, HOME and TMPDIR inside the box, the locations of pyenv and rustup, and what `--env` names. `--setup CMD` runs once in the clean copy with the network open, to fetch dependencies.

**Witness.** git status (misses 14 of 25 changes) or a walk over content, mode and time. **The walk,** before and after every run. A difference is an error and not a warning.

**Faults.** Real parsers (large) or text rules. **Text rules** in one table with a row per language: extension, comment mark, what a removed statement becomes, default build command. Operators, true and false, numbers, removed statements. Comments, Python docstrings and test files are left out. The unit is one line of a tracked file.

**Not valid.** A syntax check (finds 5 of 20), reading the output (fragile), or a build command that includes the tests (finds all 20). **The build command,** run on the clean copy first. Without one, every failure counts as caught and the report says so.

**Caught.** The check command fails in a way the clean project does not. When checks can be named, the names decide: a check that passed in every clean run and now fails. When none can be named, the exit status decides, and the clean project must pass. A command that fails without naming a failing check is "caught, check unknown".

**Naming checks.** A parser per runner that the user picks, JUnit XML (needs flags), or nine line patterns that all run on every output. **The patterns.**

**Clean runs.** The clean project runs three times before the first fault and once after the last. A check that does not agree with itself is flaky, is listed first, and never counts as a catch. One that always fails is listed and left out too.

**Caches.** Every write waits for the next whole second. After each fault the tool puts back every source file that differs from the clean copy, so that damage by one fault does not reach the next.

**Time.** The limit is 5 times the slowest clean run plus 10 seconds. A timeout runs again with twice the limit. If it times out twice it is reported as its own outcome, neither caught nor missed. After every run the process group is ended, and then any process whose working directory is in the box.

**Past bugs.** `git revert` (also undoes the tests, conflicts there), `git apply -R` (179 of 1238 clean) or `git apply -R --3way` (243). **`git diff FIX^ FIX -- SOURCE | git apply -R --3way`,** newest fix first. A fix is a non-merge commit whose subject has a fix or bug word, or whose message closes an issue, and that changes source beyond whitespace and comments. One rule for all projects says what is a test file. An undo that conflicts or changes nothing is skipped and counted. A shallow clone has no usable history and is refused for this part, with a note.

**What a past bug shows.** Fixes that changed a test are the stronger evidence and are counted apart from those that changed none. A miss is "not noticed" with its diff, and never "a hole": in the spike 9 of 15 such misses brought no bug back.

## ADR-002: what the user sees

**One command.** `python3 -m fault_planter PROJECT` with these options and no configuration file:

```
--check CMD       a check command, may be repeated           default: make test
--build CMD       builds the product and its tests           default: by language
--setup CMD       runs once in the clean copy, with network
--env NAME=VALUE  passed to every command, may be repeated
--budget TIME     90s, 30m, 8h                               default: 10m
--count N         at most N planted faults
--past N          at most N past fixes to undo, in up to a
                  quarter of the budget                      default: 10
--seed N          repeats a sample                           default: 1
--since REF       plant only in lines changed since REF
--record FILE     the dated record                           default: outside the project
--json            JSON on standard output
--no-sandbox      run without containment
```

**The sample.** All faults in file order (never reaches the last file), or at random (large files take all), or in rounds, one per file. **In rounds,** shuffled by the seed. A run stops when the budget is used, so the same seed gives the same order, and a longer budget only adds to it.

**Harmless faults.** A comment in the source (a builder can add it), or a file. **A file,** `harmless.txt` in the project's `.fault-planter/` folder, one line each: the fault's id and a reason. It is read from the last commit, or from REF with `--since`, so that an edit made beside the change under test has no effect and is reported. A line without a reason is an error. A harmless fault leaves the count and is shown apart. The id comes from the path, the line's text and the change, and not from the line number.

**Report.** First the flaky checks, then `caught 57 of 77`, then the past bugs beside it, then each miss with file, line, before and after, then the checks with what they caught, those that caught nothing in this sample last. A last line compares with the previous record for the same project and settings.

**JSON.** StrykerJS's open report format (made for a viewer, holds whole sources, has no place for past bugs) or our own. **Our own,** one flat object: `summary`, `faults`, `past`, `checks`, `notes`.

**Record.** In the project (changes the working copy, which feature 2 forbids) or outside. **Outside,** one JSON line a run, under `~/.local/state/fault-planter/`.

**Exit status.** 0: every valid fault was caught. 1: at least one was missed or timed out. 2: the run could not be made or cannot be trusted. There is no pass mark.
