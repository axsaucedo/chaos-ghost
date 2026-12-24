# Trial: the tool on five small projects

2026-12-24, at commit df77bc5, macOS, load average 30 to 50 at the start. No code was changed. Projects are in `tmp/` of the worktree, and every command starts with `python3 -m fault_planter tmp/PROJECT`.

| Project, commit | Rest of the command | Planted faults | Past fixes | Time |
|---|---|---|---|---|
| big.js cdbc06f | `--count 3 --past 1` | 0 of 3, wrong, finding 1 | 0 of 1 | 12 s |
| big.js cdbc06f | `--check 'node test/runner.js' --count 6 --past 2` | 0 of 6, finding 4 | 0 of 2 | 30 s |
| big.js cdbc06f | `--check 'node test/runner.js > "$TMPDIR/o" && ! grep -B1 "Test number" "$TMPDIR/o"' --count 15 --past 5` | 2 of 15 | 1 of 1 with a test, 0 of 3 without, 2 skipped | about 1 min |
| jsmn 25647e6 | `--count 15 --past 5` | 4 of 15 | 0 of 1 without, 24 skipped | 1 min |
| whatwg-mimetype 6a771c5 | `--count 3 --past 1` | 0 of 3, wrong, finding 1 | 0 of 1 | 10 s |
| whatwg-mimetype 6a771c5 | `--check 'node --test test/api.js test/sniff.js' --count 15 --past 5` | 7 of 15 | 1 of 1 with a test, 1 skipped | 44 s |
| bottle 4bf4816 | `--check 'python3 -m pytest -q' --count 15 --past 5` | 6 of 13, 1 invalid, 1 timed out | 4 of 5 with a test, wrong, finding 3, 1 skipped | 4 min |
| mistune f7ec702 | `--check 'python3 -m pytest -q' --count 15 --past 5` | 13 of 14, 1 timed out | 4 of 4 with a test, 0 of 1 without | 11 min |

`test/web-platform.js` of whatwg-mimetype needs packages and a download, so it is left out. The runs use `--json`, and the text report is made from that JSON by the tool's own `reporting.as_text`.

## Repeated by hand

Each in a fresh clone, under `sandbox-exec` with the shared profile and the deny-read line: 16 misses, 10 catches, 1 invalid fault, 2 timeouts, 9 undone fixes and 5 skipped fixes. All agree with the tool. Only bottle had an invalid fault. mistune had one miss, and only one of its catches was repeated. The wrong numbers below come from what the tool makes of a result, not from the planting.

## Findings

### 1. Wrong number: `make test` that does nothing passes, and every fault is "missed"

See it: `python3 -m fault_planter tmp/big.js --count 3 --past 1`, or whatwg-mimetype. Neither has a Makefile, but both have a folder named `test`. make says "Nothing to be done for `test'" and ends with 0. Expected: status 2 and a hint to give `--check`. Came: `caught 0 of 3`, status 1, a list of misses, and nothing that says no test ever ran. `make test` is the default and a folder named `test` is common, so this is the first thing many strangers see. mistune, whose folder is `tests`, stops as it should.

### 2. Wrong number: a failure that no pattern names is a miss as soon as another check always fails

See it with three files in a git repository and `--check 'python3 -m pytest -q'`:

```python
# calc.py
def add(a, b):
    return a + b

# test_calc.py
import unittest, calc
class S(unittest.TestCase):
    def test_add(self):
        for a, b, c in ((1, 2, 3), (2, 2, 4)):
            with self.subTest(a=a):
                self.assertEqual(calc.add(a, b), c)

# test_old.py
import unittest
class T(unittest.TestCase):
    def test_always_fails(self):
        self.assertEqual(1, 2)
```

Expected: `caught 2 of 2`, which `--check 'python3 -m unittest'` gives, and which pytest gives without `test_old.py`. Came: `caught 0 of 2`. pytest prints `SUBFAILED(a=1) test_calc.py::S::test_add`, no pattern reads that, and the only name left is the one that always fails. A flaky check beside it should have the same effect by the rule in `noticed`, which was not tried. It is not far away: mistune uses subtests, its past fix b3aa5b95ca is caught by `SUBFAILED` lines alone and is listed as caught by no check, and the same run found 8 flaky checks. Reading `SUBFAILED` closes this case. The rule itself stays risky for any failure without a name, such as a crash.

### 3. Wrong number: a fix that changes only docstrings counts as a past bug

See it: bottle, `past bugs noticed: 4 of 5 with a test`. The one not noticed is 62ca0c3198 "HTTP -> HTTPS everywhere", chosen for its `closes: #1500`. In `bottle.py` it changes two web addresses, both inside docstrings. ADR-001 leaves out fixes that change only comments, and planting treats docstrings as no code, so 4 of 4 is expected. `history.bare` removes comments but keeps docstrings.

### 4. Misleading: nothing says that the checks cannot fail, or that none works

- big.js, `--check 'node test/runner.js'`, which is its `npm test`: the runner prints failed tests and always ends with 0. The tool says `caught 0 of 6`. That is true for the command, but `big.js:210` breaks tests by hand and the runner prints them. A user reads "weak tests" where the fact is "the command cannot fail". When nothing at all is caught, a note should say to check that the command can fail.
- whatwg-mimetype with `throw new Error("half done");` added to `lib/utils.js`: both test files fail on the clean project and no check passes. Expected: status 2. Came: two `failing check` lines, `caught 0 of 2` and status 1. No catch was possible.

### 5. Misleading: most misses are in code that is no product

`examples` and `benchmarks` are left out, but `example`, `benchmark` and `perf` are not. Each file gets equal turns, so a few such files take most of the sample.

| Project | Folder | Share of places | Share of the 15 faults | Rate as shown | Rate without it |
|---|---|---|---|---|---|
| big.js | `perf/`, two foreign libraries, one minified | 8255 of 9693 | 11 | 2 of 15 | 2 of 4 |
| jsmn | `example/` | 204 of 470 | 10 | 4 of 15 | 4 of 5 |
| mistune | `benchmark/` | 444 of 4434 | 1 | 13 of 14 | 13 of 13 |

`make test` of jsmn never builds `example/`. Expected: the singular names and `perf` left out too, and `.min.js` files.

### 6. Inconvenient: a `git fetch` or an edit during the run throws the whole result away

See it: start a run, and after the first fault run `git fetch` in the project, or add a letter to its README. All faults still run, then the tool prints `the project changed during the run`, status 2, and no report. ADR-001 wants status 2, but the faults ran in a copy made before, so their results still hold. An editor that fetches in the background would end every long run this way. Expected: the report, then the warning.

### 7. Inconvenient: a second Ctrl-C can leave the copy behind, without a word

See it: mistune, SIGINT to the whole process group during the first clean run, and a second one 0.25 s later. `fp-bf07b1s_` stayed in the temporary folder, and the only message was `fault-planter: interrupted`. It is a matter of timing: one of 12 pairs, 10 ms to 400 ms apart, did it, and in two of them the second came after the end. A single Ctrl-C left no copy, no process and an unchanged project in all four tries, two during the clean build and two among the planted faults.

### 8. Inconvenient: the report hides what matters under the list of checks

mistune prints about 1,200 lines of checks, whatwg-mimetype about 170 and bottle about 170. `caught 13 of 14` scrolls out of sight. The names that caught none are useful, but only after a long run, since after 15 faults almost every check is there. Two more things make the report long: a fault in minified code prints lines of up to 700 characters with no sign of where they differ, and a fix not noticed prints its whole diff, 324 lines for big.js 2ea2e759d7.

### 9. Inconvenient: the text report never shows a caught or an invalid fault

The progress line has only `2 of 15 caught big.js:210`, without the id or the change, and one line can hold many faults. Repeating a catch by hand is possible only from `--json`.

### 10. Inconvenient: a past fix is skipped because one of its files is gone

big.js dd65009087 "fix issue #125" changed `big.js` and `big.min.js`. The second no longer exists, so all is skipped, although the part in `big.js` applies cleanly. In jsmn all 24 skips are reported with the same sentence. The two repeated by hand fail because `jsmn.c` is gone, not because of a conflict.

### 11. Idea: places that waste runs

- `"use strict";` removed. It is a place in every CommonJS file, and it was harmless here.
- A line of a multi-line expression removed, such as `resource[7] !== 0x70` or a row of a data table. It does not compile: 105 of 2418 removals in mistune, 24 of 1463 in bottle, 7 of 189 in whatwg-mimetype. In Python they are invalid. In JavaScript they count as caught, which the report notes. The share is small.
- Changed numbers and operators always compiled in these three projects.

### 12. Idea: smaller points in the messages

- A subfolder as PROJECT gives `... is not the top folder of a git repository`, status 2. It could name the top folder.
- mistune without `--check` stops with make's `No rule to make target `test'`. It could name `--check`. The line above it, `couldn't create cache file ... Operation not permitted`, comes from our sandbox and looks like the reason.
- A project that needs the network in its check, such as `npm test` of whatwg-mimetype, stops with a clear error, but nothing says that the network is closed or that `--setup` exists.

## The misses, judged

| Project | Misses | Not product code | Real gap | Harmless | Cannot tell |
|---|---|---|---|---|---|
| big.js | 13 | 11 | 2 | 0 | 0 |
| jsmn | 11 | 10 | 1 | 0 | 0 |
| whatwg-mimetype | 8 | 0 | 3 | 5 | 0 |
| bottle | 7 | 0 | 5 | 1 | 1 |
| mistune | 1 | 1 | 0 | 0 | 0 |
| All | 40 | 22 | 11 | 6 | 1 |

- big.js: `big.mjs` is a second copy of the library, and no test loads it.
- jsmn: `jsmn.h:390`, a removed `break`, is a good find. `{"a":{"b":1,"c":2},"d":3}` then gives sizes 3 and 1 for the two objects instead of 2 and 2, and all tests pass.
- whatwg-mimetype: the five harmless ones gave the same answers as the clean library on 400,000 generated inputs each, which is strong evidence and no proof. The three real ones changed answers. The test file that was left out may catch them.
- bottle: the disk limit of an upload, the thread-local status, the change hook of the configuration, one command line option and the charset of one error page. Read, not run.

## What held

Uncommitted and untracked work is copied and planted, also with `--since HEAD`, and `git status` is the same after it. A subfolder, a file, a folder without git, an unknown `--since` and a missing `make test` all end with status 2. Both timeouts are real hangs: by hand they were still running after 90 seconds.
