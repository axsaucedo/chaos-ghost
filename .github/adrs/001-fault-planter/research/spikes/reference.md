# Spike: reference

**Question.** Are the things we take answers from right in the cases we use: the projects' own checks, git, and mutmut?

**Answer.** The projects' own checks: yes, on three projects, once a check that always fails on this Mac is set aside. git: no, not alone. It misses 13 of 25 changes, and `git diff` itself writes to the repository. A 10-line walk of the tree sees 24 of them. mutmut: **not measured**, it could not be installed.

Everything below is measured on 2026-12-24 on macOS, unless it says otherwise. The machine is heavily loaded (load average 100 to 220 on 10 cores), so times are upper bounds and not a basis for estimates.

## Clean projects

Each project runs five times in the sandbox and once outside it, each time in a fresh copy with its own HOME and TMPDIR.

| Project | Commit | Command | Checks named in the output | Result, all six runs | Sandboxed, seconds | Outside, seconds |
|---|---|---|---|---|---|---|
| jsmn (C) | `25647e6` | `make test` | 4 programs, 16 unnamed tests in each | exit 0, all agree | 1.5 to 2.5 | 2.1 |
| gorilla/mux (Go) | `db9d1d0` | `make test` | 347, subtests included | exit 0, all agree | 18 to 47 | 70 |
| cram (Python) | `d245cca` | `make quicktest TESTOPTS=-v` | 11 files | exit 2, all agree: 7 pass, 1 fails, 3 skip | 11 to 52 | 24 |

- The sandbox changes no result. It adds a harmless `xcrun` cache warning to the C output.
- cram's `interactive.t` fails every time. macOS `patch` prints `patching file 'examples/fail.t'` with quotes and the check expects none. This is a steady failure and not a flaky one.
- cram uses `quicktest` and not `make test`, because `make test` needs `coverage`, which could not be installed. Its `pep8.t`, `pyflakes.t` and `dist.t` skip for the same kind of reason.
- An earlier round with a limit of 90 seconds timed out in 4 of its 5 sandboxed cram runs. With a limit of 400 seconds none of six did. The load caused it, not cram.

To measure again: clone from github.com at the commit, copy the clone into `BOX/src`, and run this from there:

```
sandbox-exec -D BOX=$BOX -f p.sb make test
```

with only these variables set: HOME and TMPDIR inside BOX, LANG, GOTOOLCHAIN=local, and a PATH with Homebrew and the system folders. jsmn and mux have no dependencies to fetch. Go puts its caches under HOME. Start it in its own process group with stdin closed, and end the group afterwards.
