# Spike: per-check

**Question.** How can the tool learn which check caught a fault, for any runner?

**Answer.** Read the check's output with nine line patterns. They name the failing checks of all six runners below without any flag. Passing checks are named without a flag only by cargo, node and TAP. When nothing matches, say "caught, check unknown". Measured on 2026-12-24 with 36 real outputs in [samples](samples/). Each sample starts with its project, version, command and exit status.

| Runner | Failing check named | Passing check named | When the build breaks |
|---|---|---|---|
| pytest 9.1.1 | yes, in the summary | with `-v` or `-rA` | `SyntaxError`, no check named |
| unittest, Python 3.13.6 | yes | with `-v` | names `unittest.loader._FailedTest`, not a real check |
| go test 1.25.1 | yes | with `-v` | `FAIL package [build failed]`, no check named |
| cargo test 1.95.0 | yes | yes | `error: could not compile`, no check named |
| node --test 26.15.1, spec and TAP | yes | yes | names the test **file** as the failing check |
| cram d245cca | yes, by its diff header | with `-v` | a traceback, no check named |
| jsmn, own C runner under `make test` | no pattern matches | never | the compiler's error |

## The patterns

```
^(PASSED|FAILED|ERROR) (\S+\.py(?:::.+?)?)(?: - .*)?$        pytest summary
^(\S+::.+?) (PASSED|FAILED|ERROR) +\[                       pytest -v
^(FAIL|ERROR): (\w+ \(.+\))$                               unittest
^(?:test )?(\S.*?) \.\.\. (ok|FAIL|FAILED|ERROR)$          cargo test, unittest -v
^ *--- (PASS|FAIL): (\S+)                                  go test
^ *(ok|not ok) \d+ (?:- )?(.+?)(?: # .*)?$                  TAP
^ *(✔|✖) (.+) \([\d.]+ms\)$                               node --test
^(\S+\.t): (passed|failed)$                               cram -v
^(\+\+\+) (\S+\.t)\.err$                                  cram
```

All of them run on every output, so nobody has to say which runner is used. A name seen both passing and failing counts as failing.

They agree with the runners' own totals: pytest 84 passed and 6 failed, unittest 10 and 2, cargo 115 and 13. node says 90 and 8 where we find 84 and 5, because the same subtest name stands under two parents. Treat equal names as one check.

In the planting spike 58 faults were caught in cram, go-humanize and heck. 55 named at least one check. The other 3 crashed cram itself before it could report.

## What goes wrong

- **Stopping early hides catches.** `cargo test` stops after the first failing test binary: 11 failing checks, and the doc tests never run. With `--no-fail-fast` it is 13. pytest `-x`, unittest `-f`, go `-failfast` and plain `make` do the same. So "caught by A" does not mean "not caught by B".
- **The list of checks that never catch a fault needs the names of the passing ones.** Take them from the clean run. `PYTEST_ADDOPTS=-v`, `GOFLAGS=-v` and `CRAM=-v` name them without touching the command, tried here on one project each. unittest has no such variable that we know of. `CRAM` also reaches any cram that a test starts, so it can change the result.
- **A fault can hit the runner.** pytest imports iniconfig, so a broken iniconfig stops pytest before it starts. The same holds for cram, which tests itself.
- **A test can print another runner's lines.** The patterns are anchored to the start of the line, which kept cram's nested output out here. It is not a proof.

## What it means for version 1

- Keep the nine patterns in one list, and count the names in the clean run. Print what was understood: "128 checks named", or "no check names found, results are per command".
- With no names at all, the fallback is the command: "make test caught it". Keep the output of every run so that a person can look.
- A caught fault with no name is "caught, check unknown", and is never left out of the count.
- Say "never caught one in this sample" only for checks named in the clean run, and add a warning when the runner stops early.
- Do not use names to decide whether the build broke. unittest and node invent one. The build command decides, see [planting.md](planting.md).

Not tried: jest, mocha, JUnit XML, nextest, parallel pytest, coloured output from a runner that ignores the missing terminal.
