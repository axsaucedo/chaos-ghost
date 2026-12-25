# Walkthrough

A tour of what exists and how to judge it. Every block can be pasted into a new shell in any folder. Each one that needs the demo project makes it new in its first line, so you can take the steps in any order and repeat them. Every block but the last, which runs our own checks, was run that way on 2026-12-25, on a busy Mac. Times are from there.

## What it is

fault-planter tells you how much your checks notice. It plants small known faults in a copy of your project, one at a time, runs your own checks on each, and counts how many they catch. It is for anyone who relies on checks written by agents, or by themselves, and wants to know where they are blind. It is checked against real programs: the same edits made by hand, git, the compilers, the test runners and the operating system.

The number says whether your checks react to a change. It does not say whether they expect the right answer.

## How it is built

![Your project is copied into a sandbox, faults go in one by one, your checks run, and a judge fills the report and the record](docs/walkthrough/00-architecture.svg)

*A drawing of the parts, not output of the program. File: `docs/walkthrough/00-architecture.svg`.*

It is about 1,600 lines of Python with nothing installed. A run copies your project into a temporary folder. The fault finder reads its lines and its history, and puts one change at a time into the copy. The build command says whether the change is valid. Then your checks run in the copy, in a sandbox of macOS that can write only there. The judge compares each run with the clean runs and names the check that failed.

State lives in two places: the marks in your own repository, if you make any, and one line for each run in a record outside it.

Deliberately not there: a parser for each language, a service, a database, a pass mark, and any judgement by a model.

## Set up

You need macOS, Python 3.13, git, make, and a C compiler for step 15. The first command below looks for Python, git and make.

```sh
make -C fault-planter setup
sh docs/walkthrough/demo.sh
```

The first command takes a second and prints `ready`. The second takes one more and makes two throwaway projects: `tmp/demo/shop`, a small Python shop with two past bugs, and `tmp/demo/till`, a small C program. It replaces older ones there, so keep nothing of yours in that folder.

The program is not installed. `PYTHONPATH=fault-planter` in front of a command tells Python where it is.

On another machine, run `git clone https://github.com/axsaucedo/fault-planter.git` and put the full path of that folder in place of `fault-planter` everywhere.

## Feature tour

### 1. See the look

Nothing is planted here. It draws a recorded run on pflag, a public Go library, so it takes five seconds.

```sh
make -C fault-planter look
```

![The progress of a recorded run, a box with two bars, and the first missed faults](docs/walkthrough/01-look.svg)

*The command, terminal of 100 columns, no ph, first part. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/01-look.svg`.*

![The box in one flat purple, the colour that the shader of ph looks for](docs/walkthrough/02-look-in-a-pane.svg)

*The same command as it is in a pane of ph (`PH_PANE` is set), 100 columns, only the box and the first miss. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/02-look-in-a-pane.svg`.*

- **Right:** the bars fill in a fifth of a second and stop. In a ph pane the box, the bars and the bold figures glow and turn in colour, and green, amber and red do not.
- **Broken:** flat purple in a ph pane with no light in it, or a line that is broken in two by the edge of the window.

### 2. Count what the checks catch

This is the whole idea. The tool copies the shop, runs its `make test` three times, then plants 21 small faults one after the other and runs the checks on each. It takes about 40 seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl
```

![A list of faults with their outcome, and a live line with a bar of the time used](docs/walkthrough/03-live.svg)

*The same command while it runs, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/03-live.svg`.*

![The report: caught 16 of 21, and the five misses with the line before and after](docs/walkthrough/04-report.svg)

*The report of the same command, 100 columns, up to the past bugs. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/04-report.svg`.*

- **Right:** `caught 16 of 21`, and under it five misses, each with its file, line, and the change.
- **Broken:** another number, or a fault listed as missed that `make -C tmp/demo/shop test` notices when you make the same change by hand.

### 3. See which check caught what

No new command. Scroll down in the report of step 2.

![Bars for each command and each check, with how many faults they caught](docs/walkthrough/05-checks.svg)

*The end of the report of step 2, without the notes, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/05-checks.svg`.*

- **Right:** `test_many` caught the most, with 9. `test_the_shop_is_there` caught none, because it only looks whether the file can be loaded.
- **Broken:** that last test with a catch, or a test that is not in the list.

### 4. Bring past bugs back

The shop has fixed two bugs. This undoes each fix in the copy and looks whether today's checks notice. `--count 0` plants nothing else. About eight seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --count 0 --past 5
```

![One of two past bugs is not noticed, with the diff that brought it back](docs/walkthrough/06-past-bugs.svg)

*The report, 100 columns, up to the commands. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/06-past-bugs.svg`.*

- **Right:** the fix that came with a test is noticed, `1 of 1 with a test`. The other is not, and its diff shows `>= 5000` turned into `> 5000`.
- **Broken:** both noticed, or both not.

### 5. Close a miss

Two of the five misses and the past bug say the same: nobody tests an order of exactly 50.00. Count, write that test, and count again. About 75 seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl
cat >> tmp/demo/shop/test_shop.py <<'END'


class Edge(unittest.TestCase):
    def test_exactly_50_00_ships_for_free(self):
        self.assertEqual(shop.shipping(5000), 0)
END
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl
```

![The new report with 18 of 21 caught, and a last line that compares it with the run before](docs/walkthrough/07-closed.svg)

*The second report, after the new test, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/07-closed.svg`.*

- **Right:** the second report says `caught 18 of 21`, both past bugs noticed, and a last line that says `was 16 of 21`. The change was not committed when it ran: the tool takes your files as they are.
- **Broken:** still 16, or no comparison in the last line.

### 6. Look only at a branch

The branch `gift-wrap` adds one function with half a test. `--since main` plants only in the lines that the branch changed. About 20 seconds.

```sh
sh docs/walkthrough/demo.sh
git -C tmp/demo/shop switch -q gift-wrap
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --since main
```

![Caught 8 of 11, and every miss is in the new function](docs/walkthrough/08-branch.svg)

*The report, 100 columns, up to the checks. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/08-branch.svg`.*

- **Right:** `caught 8 of 11`, and every miss lies in lines 22 and 23, the new function.
- **Broken:** a miss in `price` or `shipping`, which the branch does not touch.

### 7. Give it a time budget

The run ends when its time is used, clean runs included. The default is ten minutes. This one takes 20 seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --budget 20s
```

![The box says that the budget of 20s ended the run, and after how many places](docs/walkthrough/09-budget.svg)

*The report, 100 columns, up to the commands. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/09-budget.svg`.*

- **Right:** it ends within a few seconds of 20, and the box says how many of the 21 places it reached. That number depends on how busy your Mac is.
- **Broken:** it runs to the end of all 21, or far past the 20 seconds.

### 8. Repeat a sample

A seed picks the faults and their order. The same seed gives the same sample, so two runs can be compared. About 20 seconds for both.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 4 --seed 7 2>&1 | grep 'of 4'
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 4 --seed 7 2>&1 | grep 'of 4'
```

![The same four faults with the same ids, twice](docs/walkthrough/10-seed.svg)

*Both runs one after the other, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/10-seed.svg`.*

- **Right:** the same four ids in the same order, twice. With `--seed 8` they differ.
- **Broken:** any difference between the two lists of faults. The second run also has a line that starts with `since`, which compares it with the first.

### 9. Mark a fault as harmless

`saved > 0` and `saved >= 0` do the same here, since taking off nothing changes nothing. No test can catch that, so say so, with a reason, and commit it. About 30 seconds.

```sh
sh docs/walkthrough/demo.sh
mkdir -p tmp/demo/shop/.fault-planter
echo '96a54e6a0dd7 taking off nothing changes nothing' > tmp/demo/shop/.fault-planter/harmless.txt
git -C tmp/demo/shop add tmp/demo/shop/.fault-planter
git -C tmp/demo/shop commit -q -m 'mark a harmless fault'
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0
```

![Caught 16 of 20, harmless 1](docs/walkthrough/11-harmless.svg)

*The report, 100 columns, up to the commands. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/11-harmless.svg`.*

- **Right:** `caught 16 of 20` and `harmless 1`, where step 2 had 16 of 21. Without the commit the mark has no effect.
- **Broken:** the fault `96a54e6a0dd7` is still among the misses.

### 10. Find a flaky check

The branch `flaky` has a test that fails in every second run. Such a test must never get the credit for a catch. About ten seconds.

```sh
sh docs/walkthrough/demo.sh
git -C tmp/demo/shop switch -q flaky
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 4
```

![A line in amber names the flaky check above the box](docs/walkthrough/12-flaky.svg)

*The report, 100 columns, from the flaky check to the commands. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/12-flaky.svg`.*

- **Right:** `flaky check: test_sometimes` stands above everything else, and it is not among the checks that caught something.
- **Broken:** no such line, or a catch for `test_sometimes`.

### 11. Try to break out

Here the check itself tries to write into your project. Three seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --check 'touch tmp/demo/shop/HACKED'
ls tmp/demo/shop
git -C tmp/demo/shop status --short
```

![The write is refused with Operation not permitted, and the folder has no new file](docs/walkthrough/13-contained.svg)

*The commands after the first, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/13-contained.svg`.*

- **Right:** `Operation not permitted`, no file `HACKED`, and nothing from `git status`.
- **Broken:** a file `tmp/demo/shop/HACKED`. Then stop using the tool and say so.

### 12. Use it from a program

An agent or a script reads JSON and the exit status: 0 when all are caught, 1 when one is missed or ran too long, 2 when the run could not be made or trusted. Six seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 1 --json > tmp/demo/run.json; echo status $?
head -32 tmp/demo/run.json
```

![The exit status and the start of the JSON, with a summary and the first fault](docs/walkthrough/14-json.svg)

*The run and the file, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/14-json.svg`.*

- **Right:** `status 0`, since the one planted fault is caught, and the same number in `exit` inside the JSON.
- **Broken:** a status that differs from `exit`, or colour codes in `tmp/demo/run.json`.

### 13. Send it into a pipe

Away from a terminal there is only plain text. `NO_COLOR=1` does the same on a terminal. Ten seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 3 2>&1 | head -18
```

![The same report as plain text without colour, box or marks](docs/walkthrough/15-plain.svg)

*The command, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/15-plain.svg`.*

- **Right:** no colour, no box, no marks.
- **Broken:** odd signs such as `[0;38;2` in the text.

### 14. Read the record

Each run that gives a report leaves one line, so that a number that falls is seen. In this tour it goes to `tmp/demo/record.jsonl`. Without `--record` it goes to `~/.local/state/fault-planter/record.jsonl`. Each block of this page starts that file again. This one plants one fault and shows its line. About eight seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0 --count 1
tail -n 1 tmp/demo/record.jsonl | python3 -m json.tool
```

![One record with the date, the commit, the settings and the counts](docs/walkthrough/16-record.svg)

*The last command, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/16-record.svg`.*

- **Right:** the date, the commit, your settings and the counts of this run.
- **Broken:** no new line after a run that gave a report. Steps 11, 16 and 17 give none and leave no line.

### 15. Try another language

The same tool on a small C program. There is no plugin for C, only swaps on lines of text and a build command that says which of them compile. About 20 seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/till --past 0 --record tmp/demo/record.jsonl
```

![Caught 5 of 8 in C, with two faults that did not compile](docs/walkthrough/17-c.svg)

*The command, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/17-c.svg`.*

- **Right:** `caught 5 of 8` and `invalid 2`: two faults did not compile and count neither way. Two misses are in `clear`, which nothing tests.
- **Broken:** the invalid ones counted as caught.

### 16. Give it a check that cannot work

Checks that fail before anything is planted would make every number wrong, so the tool refuses. Three seconds.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --check 'echo no tests here; false'; echo status $?
```

![A red mark, the reason, the output of the check, and status 2](docs/walkthrough/18-refused.svg)

*The command, 100 columns. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/18-refused.svg`.*

- **Right:** a red mark, the output of your command, a hint, and `status 2`.
- **Broken:** a report with numbers in it.

### 17. Stop it

Start it, wait for two or three faults, and press Ctrl-C.

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl --past 0; echo status $?; git -C tmp/demo/shop status --short; ls "$TMPDIR" | grep '^fp-'
```

![Two outcomes, then interrupted, and a clean terminal](docs/walkthrough/19-stopped.svg)

*The run after eight seconds, 100 columns. The picture script sends the same signal that Ctrl-C sends, and prints the status. A rendering of the program's real output, not a photograph of a window. The shader of ph is not in it. File: `docs/walkthrough/19-stopped.svg`.*

- **Right:** `interrupted`, the cursor is back, the live line is gone, and after `status 2` nothing more is printed. `git status` and the search for left folders have nothing to say. No report comes: the work of a stopped run is lost.
- **Broken:** a cursor that stays hidden, or a folder `fp-...` at the end. Another run that is still going has one too.

## Try it on your own things

Start with one small repository of yours whose checks take seconds, and with few faults. As it stands, this runs on the demo shop. Put the full path of your project in place of `tmp/demo/shop` in the last line:

```sh
sh docs/walkthrough/demo.sh
PYTHONPATH=fault-planter python3 -m fault_planter tmp/demo/shop --record tmp/own-record.jsonl --count 3 --past 3
```

- **It reads** the whole folder and its git history. It copies all of it, ignored files too, so a project with gigabytes of build output takes long and needs the room.
- **It writes** a copy in your temporary folder, which it removes, and one line in the file after `--record`, or in `~/.local/state/fault-planter/record.jsonl` if you leave that out. It writes nothing into the project, and compares every file before and after.
- **To undo it,** delete that line, or the file.
- Your checks run for real. They cannot reach the network, except in `--setup`. They can reach services on localhost, so stop a local database that you care about. They can also read other files on this Mac, though they cannot send them anywhere.
- If the project has no `make test`, give its command with `--check`. If it needs dependencies fetched, give `--setup`.
- Count on at least one whole run of your checks for each fault, and four more. Checks of one minute and the default ten minutes give about four faults.

**It has never been tried on any of your repositories, and not on phactory.** It has run on copies of ten small public ones: pflag, toml, mistune, bottle, cram, go-humanize, heck, big.js, jsmn and whatwg-mimetype. It runs on itself only in part.

## What is not there

- Linux and Windows. The sandbox is the one of macOS.
- Faults in languages other than Python, Go, Rust, JavaScript, TypeScript and C. Other files are counted and left alone.
- A way to tell harmless misses from real ones. In a trial about a third of the misses in product code were harmless.
- A report from a run that you stop. Its work is lost.
- The planted change in the progress line. You see it only in the report.
- Checks that open a terminal of their own. The sandbox gives out none, so they fail before anything is planted.
- A second opinion on the faults from another tool, mutmut for example. It could not be installed.
- A tidy live line when you make the window narrower during a run. A piece of it can stay.
- **Only you can judge the look.** Nobody has seen it in a real window or under ph's shader. The checks compare its colours and widths, and cannot say whether it is good.

## If something looks wrong

```sh
make -C fault-planter test
```

It runs 88 checks in five to ten minutes and prints how many have a source of truth that is not us. They are in `tests`. `make -C fault-planter holdout` runs 44 more, written by workers who did not build the features, in about ten minutes. Read `fault_planter/__main__.py` first: `main` and `measure` are the whole run from top to bottom. The design is in `.github/adrs/001-fault-planter/adrs/ADR-001-how-a-run-works.md`. `sh docs/walkthrough/pictures.sh` takes all pictures of the tour again, in about six minutes, and makes `tmp/demo` new for each.
