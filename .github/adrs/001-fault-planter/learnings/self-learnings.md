# Learnings: the planter on its own suite

## The numbers

The runs plant in a clone of the branch without the holdouts, with `--past 0`. The whole suite takes ten minutes on this busy machine, so the command is the largest part that is useful at a clean run of four to five minutes. Its names stand below the table. Inside our own sandbox the checks about containment are skipped.

| Seed | Budget | Caught | Missed | Invalid | Timed out | Planted | Minutes |
|---|---|---|---|---|---|---|---|
| 1 | 3h | 27 of 36 | 9 | 1 | 0 | 37 of 1018 | 174 |
| 2, stopped by hand | 2h | 3 of 5 | 2 | 1 | 0 | 6 of 1018 | 50 |
| 3, stopped by the overseer | 2h | 9 of 11 | 2 | 0 | 0 | 11 of 1020 | 56 |

```
python3 -m fault_planter CLONE --past 0 --seed 1 --budget 3h --json --record FILE --check 'python3 -m tests --first Contained Copy Refused Damage prints_without_end given_build_command every_check_runs nothing quiet where_faults_go Harmless Past. PastFlaky PastByGit Since Flaky SubTests Tap Trust names.Report Recorded Record. clean_run_that_hangs'
```

- 2026-12-25. The run with seed 1 ended with status 2 and left no record, because a script of mine that looked at it wrote a `__pycache__` folder into the clone. The tool named the four paths. The faults ran in the copy, so the report holds.

## The misses of seed 1

Real gaps, each with a check now. Every check fails with the fault planted by hand in a sandbox, except the last one, where the function was called by hand there.

- `budget.py:15` `4f6a36f16ac4`, `* 60` to `/ 60`. No check looked at a budget over ten minutes. The record now shows that 60m and 1h are the same.
- `running.py:146` `c804d00d5655`, the message about a copy that stays behind is removed. An access rule now keeps one folder from being deleted.
- `faults.py:31` `f1dfa2db2f02`, `||` stays `||`. Few operators were looked at. One check now has a line for each.
- `faults.py:82` `f33c3168babc`, the text that an id is made from changes. The checks asked the tool for its ids first. A literal id is now in a check, because projects commit ids.
- `naming.py:40` `2cbf90deea5e`, the tool forgets that a runner names what passes. It matters when a failure has a name that no clean run showed.
- `running.py:63` `1cc9cf576ec4`, `or` to `and` in the search for the main checkout. Only runs with a sandbox get there, so no check inside a sandbox can catch it. The checks outside did not cover it either, and now one has a repository with `--separate-git-dir`.

I believe these are harmless. The orchestrator decides, and nothing is marked.

- `budget.py:8` `2e6ee4a6b649`, a budget may have 10 digits instead of 9. Both are longer than any run.
- `budget.py:35` `92ab840e36c5`, the first guess for the time of one fault is 3 seconds longer than the clean runs instead of 2. It is a guess, and it only decides whether a budget that is a second too short is refused.

Not reachable in this run, and no gap:

- `__main__.py:80` `9d68999695d2`, "and the network is closed" to "or the network is closed". The words show only with a sandbox. A check outside looks for "the network is closed except in --setup", and one word before it makes no difference to a reader.

No miss of seed 1 uncovered a bug in the product, and none was in dead code.

## The run with seed 2

- 2026-12-25. It is not the second number. The seventh fault, `running.py:165` `1e1fda126ace`, "or" to "and" in the time limit of a command, made the tool wait for ever, and one check waited with it. The limit for this suite is 23 minutes and then 47 more, so this one fault would have taken most of the two hours. I stopped the run after 50 minutes and gave every start of the tool in the suite a limit of five minutes. I then started seed 3, so that none of its faults was seen before.
- `reporting.py:54` `4b86f47f92ba`, more than one command to more than two. A real gap, and its check found a bug in the product: with two commands that each have a check of the same name, the report counted a catch for both when one had it. Fixed.
- `record.py:53` `0a7cc56bba0f`, "project and settings" to "project or settings" in a message. I believe that it is harmless. "and" and "or" are operators in Python and also words in every English message, so this kind comes back.

The runs with seeds 2 and 3 use the command above with one more name, `every_operator`, and with the checks that the misses of seed 1 brought.

## The run with seed 3

- 2026-12-25. The overseer stopped it after 56 minutes, because it was too slow. Eleven faults are too few for a number. So there is no second number yet, and only seed 1 ran to its end.
- `faults.py:6` `70ce3be14718`, a Python string may have a prefix of three letters instead of two. I believe that it is harmless, because Python has no such prefix.
- `__main__.py:334` `d1ac38dadcf1`, the JSON is not flushed at once. I believe that it is harmless, because Python writes it out when it ends, a moment later.

## Why one fault costs minutes on this suite

- 2026-12-25. The run with seed 1 took about 4 minutes for each fault. I timed one clean run, of a slightly larger selection than the final command: 291 seconds at a load of about 30 to 50 on 10 cores. 56 checks took 552 seconds together, two at a time. The processor time was 228 seconds, 166 of them in the system, so much of the rest is waiting.
- Most checks start the whole tool one or more times, and each start copies a project, runs its command three times before the first fault and once after the last, and waits up to a second before a write. A user has this cost when the checks start programs. It is the suite and not the planting that is slow.
- A miss costs one whole run of the command. A caught fault runs again until a check that caught it has three confirmed catches. In seed 1 the 27 catches came from about 15 different checks and only one had more than three, so by the outcomes about 23 of the 27 ran twice. `--first` makes these runs shorter, but the checks for the record come last, and their catches cost almost two whole runs.
- What a user can do: give a short `--check`, let it stop at the first failure, put a limit on whatever can hang, and use `--since` or `--count`.

## Using the tool

- 2026-12-25. The progress line shows no change, only the place and the id, so a miss cannot be read before the run ends.
- 2026-12-25. An interrupted run prints no report. Three hours of work can be lost with one Ctrl-C.
- 2026-12-25. The progress line has no time, neither for one fault nor for what is left.
- 2026-12-25. `git clone` of a local folder shares its object files. When another worktree writes the same object again, its time changes in the clone too, and the tool says that the project changed. `--no-hardlinks` avoids it. I believe this from the content of the eight files, and did not repeat it on purpose.

## The sample with seed 4

- 2026-12-25. A sample sized for 45 minutes, on the word of the overseer: `--seed 4 --count 20 --budget 45m`, with the command of seeds 2 and 3. It ended by itself after 44 min 35 s with **7 of 10 caught**, 10 of 1020 places planted. It is a sample of ten and no rate of the project. It ran on commit c6fcc56 without the holdouts, so without the look: the checks of the look need a terminal, and the sandbox gives out none.
- `budget.py:43` `fd8ca6a0bef2`, the budget that is said to be needed. No gap: the selection leaves out the check for it. Planted by hand, `Budget.test_clean_runs_that_use_the_budget_end_with_the_budget_that_is_needed` fails.
- `reporting.py:27` `36da8f5a7391`, a long line is shown with `...` in front of its true start. A real gap, with a check now.
- `faults.py:100` `ce91a9742321`, a file that is not UTF-8 gets the faults of the file before it. A real gap: the old check compared sets, and a set hides what comes twice. It counts them now.
- Both checks were seen failing with the fault planted by hand.

## Why one fault costs five minutes, measured

- 2026-12-25. In this sample the four clean runs took about 250 seconds each at a load of 7 to 11, so 17 of the 45 minutes went before and after the faults. The ten faults took 28 minutes, 2.8 minutes each. The three misses took 216, 219 and 229 seconds, and the catches between 3 and 439 seconds. Seed 3 needed 56 minutes for eleven faults, clean runs included, which is where the five minutes come from.
- A clean run is slow because its checks start the whole tool. One start on a project of one line, with the check `true` and one fault, takes 3.1 to 3.8 seconds. In a profile of 3.75 seconds, 1.5 went into `lsof`, which looks after each of 8 commands for processes that left their group (0.2 seconds each with 946 processes on the machine), and about 1.5 into waiting until a changed file has a newer time stamp. Both are there for safety and for right answers, so they stay.
- The kernel had 41 of the 52 processor minutes of the sample, which fits `lsof` and the many starts.
- A user meets the first part, a whole run of the checks for each fault and often two for a catch. The second part is about a second for each run of a command, which matters only for checks that start this tool, or that take no time at all.
