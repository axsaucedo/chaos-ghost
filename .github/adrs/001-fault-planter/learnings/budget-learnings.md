# Learnings: budget, harmless faults, record

- 2026-12-24. The time that a fault will take is the median of the faults so far. One fault that hangs takes up to 15 clean runs plus 30 seconds, and a mean would then end the run far too early. Before the first fault the clean runs give the guess.
- 2026-12-24. A running fault may finish, so one that hangs near the end takes the run past its budget. A past fix that hangs can use up the time for planted faults, and the run then ends with status 2 and says so.
- 2026-12-24. The last clean run gets its usual time limit even when the budget is gone. Ending it early would throw away the whole result.
- 2026-12-24. The search for past fixes in the history also takes time, up to a few git calls for each commit that looks like a fix. It counts in the quarter.
- 2026-12-24. ADR-002 has no JSON field for the change since the last record. With `--json` the line goes to standard error.
- 2026-12-24. Harmless faults stand last in `faults[]`, because they never run and their count must not depend on the budget. `places` includes them.
- 2026-12-24. A record is compared by the path of the project. Another worktree of the same repository starts a new series. Values of `--env` are left out, so two runs that differ only in a value are compared.
- 2026-12-24. By TAP 14 the first free `#` starts the directive, so `# note # todo` is no TODO. A TODO or SKIP line now names no check at all.
- 2026-12-24. The two checks that --budget and --record are refused as options of later phases ended with those options. The first became a check that a budget such as `10` or `0s` is refused, the second one that a record inside the project is refused.
- 2026-12-24. Speed. In the four hand checks and the seed check no run is without use. The time goes to two places in the tool: every write waits for the next whole second, two for each fault, and `lsof` takes 0.2 s after each command. The write of the next fault need not wait, since no command has run since the last file was put back. That would save up to a second for each fault, but ADR-001 says that every write waits, so it stays as it is.
