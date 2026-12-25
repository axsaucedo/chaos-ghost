# Learnings: the planter on its own suite

## The numbers

Both runs plant in a clone of the branch without the holdouts, with `--past 0`. The whole suite takes ten minutes on this busy machine, so the command is the largest part that is useful at a clean run of four to five minutes. Its names stand below the table. Inside our own sandbox the checks about containment are skipped.

| Seed | Budget | Caught | Missed | Invalid | Timed out | Planted | Minutes |
|---|---|---|---|---|---|---|---|
| 1 | 3h | 27 of 36 | 9 | 1 | 0 | 37 of 1018 | 174 |
| 2, stopped by hand | 2h | 3 of 5 | 2 | 1 | 0 | 6 of 1018 | 50 |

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

No miss uncovered a bug in the product, and none was in dead code.

## The run with seed 2

- 2026-12-25. It is not the second number. The seventh fault, `running.py:165` `1e1fda126ace`, "or" to "and" in the time limit of a command, made the tool wait for ever, and one check waited with it. The limit for this suite is 23 minutes and then 47 more, so this one fault would have taken most of the two hours. I stopped the run after 50 minutes and gave every start of the tool in the suite a limit of five minutes. The second number comes from seed 3, so that none of its faults was seen before.
- `reporting.py:54` `4b86f47f92ba`, more than one command to more than two. A real gap, and its check found a bug in the product: with two commands that each have a check of the same name, the report counted a catch for both when one had it. Fixed.
- `record.py:53` `0a7cc56bba0f`, "project and settings" to "project or settings" in a message. I believe that it is harmless. "and" and "or" are operators in Python and also words in every English message, so this kind comes back.
