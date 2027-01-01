<h1 align="center"><img src="docs/banner.png" alt="chaos-ghost: plants faults to see if tests notice" width="820"></h1>

A tool that plants small known faults in a copy of your project, runs your own checks on each one, and counts how many they catch. Every fault they miss is listed with its file, its line and the change, so each is a precise piece of work: write the check that catches it, or delete the code.

![A film of a terminal: the tool plants eight faults in a small shop one by one, its tests catch six, and the report shows the two that they miss, each with the line before and after.](docs/film.svg)

It works with any check that is a command: `make test`, `go test ./...`, `pytest`, a linter. The project is called chaos-ghost, the Python package in it `fault_planter`, and its messages and the folder of its record say `fault-planter`: all three are the same tool.

## What the number means

**`caught 6 of 8` shows whether your checks react when the code changes. It does not show whether they expect the right answer.** A test that is strict about a wrong result catches faults and keeps the bug.

- Tests that copy today's output score high and lock today's bugs in. Look at the past bugs beside the number.
- The number belongs to the sample. Every file gets equal turns, so it is not the rate of the whole project, and small differences between two runs are noise.
- Some misses are harmless, because the change makes no difference. The tool cannot tell. In a trial on five public projects about a third of the misses in product code were harmless.
- There is no pass mark.

## What you need

macOS, Python 3.13 or later, git and make. Nothing is installed, and nothing but Python's standard library is used. It was built and tested on macOS only, because the sandbox that keeps faulty code in is the one of macOS.

## Try it

```sh
git clone https://github.com/axsaucedo/chaos-ghost
cd chaos-ghost
make setup                    # looks for Python, git and make, and prints: ready
make look                     # draws a recorded run on a public Go library, in five seconds
sh docs/walkthrough/demo.sh   # makes a throwaway shop with five tests in tmp/demo
python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl
```

The last command is the film above without a limit of eight: it takes about half a minute. Its report begins with `caught 16 of 21` and then shows each fault that was missed. Its exit status is 1, because faults were missed.

The shop has also fixed two bugs in its history, one of them without a test. The run above has already looked at them, and with `--count 0` the tool does only that. It undoes each fix in the copy and looks whether today's tests notice:

```sh
python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --count 0 --past 5
```

The report says `1 of 1 with a test, 0 of 1 without`: undoing the fix that came with a test is noticed, and undoing the other is not.

![A film of a terminal: one of two past bugs is not noticed and shown with its diff, a test for it is added, and the second run notices both.](docs/film-past.svg)

[WALKTHROUGH.md](WALKTHROUGH.md) shows every feature in 17 steps on the same shop, with pictures of the real output.

## On your own project

Start with a small repository whose checks take seconds. The program is not installed, so tell Python where the clone is:

```sh
export PYTHONPATH=/path/to/chaos-ghost
python3 -m fault_planter ~/code/shop --count 5                            # make test, five faults
python3 -m fault_planter ~/code/shop --check 'go test ./...' --budget 1h  # another command, more time
python3 -m fault_planter ~/code/shop --since main                         # only what this branch changed
python3 -m fault_planter ~/code/shop --count 0 --past 20                  # only past bugs
python3 -m fault_planter ~/code/shop --json                               # for a program or an agent
```

A past bug is a commit that says fix or bug or closes an issue, but not a revert or one of docs, tests, refactors, typos, style, build, CI or chores. `--help` lists all options. The exit status is 0 when every planted fault was caught, 1 when one was missed or ran too long, and 2 when the run could not be made or trusted. Past bugs do not change it: with `--count 0` it is 0 also when one is not noticed, so a script reads them from `--json`.

**How long it takes.** One run of your checks, times the faults, and more: the checks run three times before the first fault and once after the last, a miss costs one whole run, and a catch is often run a second time. So with checks that take a minute, the default budget of 10 minutes plants about four faults. Give `--check` a quick part of your checks, or plant only what a branch changed.

**When you stop it.** Ctrl-C, SIGTERM or SIGHUP stops a run at once. If a planted fault was already tried, the report of those tried so far is printed, with the note `interrupted after N of M places` and status 2, and nothing is written to the record. The clean run after the last fault is missing then, so a check that turned flaky can count as a catch: a second note says so. Before that the run only says that it was interrupted.

**What it does to your machine.** Your working copy is never written to. The tool compares every file before and after, and says so if something changed. Faulty code runs in a copy, in a sandbox: it can write only there, open no connection beyond localhost, and not signal your other programs. It gets a short list of environment variables and none of your tokens, unless you pass one with `--env`. When a check is over, the tool ends the check's own programs, and every other program of yours whose working folder is still in that copy. Two things stay open. Faulty code can reach services on localhost, so stop a local database that you care about. And it can read files outside the project, keys and tokens in your home folder too. A proxy or a tunnel on localhost is a way out for what it reads. One thing is not covered: a process that a check starts in a session of its own, and that leaves the copy for another folder, runs on after the tool has ended, still inside the sandbox. Each run adds a line to `~/.local/state/fault-planter/record.jsonl`, which holds the commands, so do not write a secret into one.

## What works

- Faults in Python, Go, Rust, JavaScript, TypeScript and C: swapped operators, true and false, numbers, removed statements
- Any check command, and more than one: the report says what each command caught
- The check that caught each fault, by name, for pytest, unittest, go test, cargo test, node, TAP and cram
- Past bugs: fixes from the git history are undone, and the report says which of them today's checks notice
- Only the lines that a branch changed, with `--since`
- A time budget, and a seed that repeats a sample
- Flaky checks are found first and never get the credit for a catch
- A fault can be marked as harmless, with a reason, in `.fault-planter/harmless.txt`, a file that you commit ([step 9](WALKTHROUGH.md#9-mark-a-fault-as-harmless))
- A dated record, which says what changed since the last run with the same settings
- Colour and a live line on a terminal, plain text in a pipe, JSON with `--json`

## What is missing on purpose

- Linux and Windows. Without the sandbox a fault could delete real files, and `--no-sandbox` is there for those who accept that
- A parser for each language. Faults are edits to single lines of text, and a build command tells which of them are valid. Files in other languages are counted and left alone
- A pass mark, and any judgement by a model
- A way to tell harmless misses from real ones

**Take care:** a check that opens a terminal of its own fails before anything is planted, because the sandbox gives out none: leave it out with `--check`. The tool copies the whole folder, ignored files too, so a project with gigabytes of build output takes long. After a hard kill or a power loss that copy, with a `.env` if you have one, stays in your temporary folder as `fp-*`, and no later run removes it. Few people have used it yet: please [open an issue](https://github.com/axsaucedo/chaos-ghost/issues) when a number looks wrong.

## How it is checked

The checks start the real program from outside, on small projects that they make, and each says where its expected answer comes from.

- `make test` has 92 checks. 57 get their answer from something that is not us: 50 from a real program run live, such as git, the shell, a test runner or the sandbox, 6 from recorded output and 1 from a specification. The other 35 rest on our own rule.
- `make holdout` has 44 more, written from the design by somebody who did not see the code.
- On 27 December 2026, on a Mac with Go and Rust, 87 of the 89 checks of that day passed and none failed, and all 44 holdout checks passed. Two were skipped and say why: they need clones of two public projects in `tmp/clones`, which the repository does not hold. `tests.test_budget` measures seconds: on a very busy machine it can fail, and passes alone, with `python3 -m tests quarter`.
- On 24 December 2026 the tool ran on copies of five public projects (big.js, jsmn, whatwg-mimetype, bottle and mistune), and 38 of its results were repeated by hand in a fresh clone. All agreed. The same trial found three wrong numbers, which are fixed and have checks now. [The record of that trial](.github/adrs/001-fault-planter/learnings/trial-learnings.md) has the details.
- On its own checks the tool has only run samples, because one fault there costs minutes. The last one caught 7 of 10. The four samples missed 16 faults in all: 9 were real gaps, and each has a check now, 1 was a fault that a check outside the sample catches, and 6 we take to be harmless, such as "and" to "or" in a message.

```sh
make lint      # standard library only, and none of the tools that FORBIDDEN.md rules out
make test      # five to ten minutes. Needs a C compiler, and skips some checks without Go or Rust
make holdout   # 10 to 15 minutes
make test-all  # both with one count, and red if a check is skipped: before a merge, with make lint
```

[adrs/](adrs/README.md) says how it is built.

## License

[Apache-2.0](LICENSE). [NOTICE](NOTICE) says what comes from others.
