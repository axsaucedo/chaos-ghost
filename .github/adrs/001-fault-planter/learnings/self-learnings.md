# Learnings: the planter on its own suite

## The numbers

Both runs plant in a clone of the branch without the holdouts, with `--past 0`. The whole suite takes ten minutes on this busy machine, so the command is the largest part that is useful at a clean run of four to five minutes. Its names stand below the table. Inside our own sandbox the checks about containment are skipped.

| Seed | Budget | Caught | Missed | Invalid | Timed out | Planted | Minutes |
|---|---|---|---|---|---|---|---|
| 1 | 3h | 27 of 36 | 9 | 1 | 0 | 37 of 1018 | 174 |

```
python3 -m fault_planter CLONE --past 0 --seed 1 --budget 3h --json --record FILE --check 'python3 -m tests --first Contained Copy Refused Damage prints_without_end given_build_command every_check_runs nothing quiet where_faults_go Harmless Past. PastFlaky PastByGit Since Flaky SubTests Tap Trust names.Report Recorded Record. clean_run_that_hangs'
```

- 2026-12-25. The run with seed 1 ended with status 2 and left no record, because a script of mine that looked at it wrote a `__pycache__` folder into the clone. The tool named the four paths. The faults ran in the copy, so the report holds.
