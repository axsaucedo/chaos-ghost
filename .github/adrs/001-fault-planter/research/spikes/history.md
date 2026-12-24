# Spike: history

**Question.** Can an old fix be undone in today's source, with today's tests left alone, and do today's checks notice?

**Answer.** Yes. Pipe the source part of the fix into `git apply -R --3way`. In five projects 138 of 790 candidate fixes (17%) still undo cleanly. Of 39 replayed fixes that also changed a test, 28 make a test that the fix itself changed or feeds fail, and 2 more fail another test. 7 are missed: 5 of them change no behaviour, and for 2 the tests are skipped because a package is missing. **A miss alone does not prove a hole.** Of 15 misses among fixes with no test, 4 bring a real bug back (shown by running the code), 9 bring none back here (read), and 2 are open.

Measured 2026-12-24 on macOS, git 2.54, load average 100 to 220. Everything here is measured unless it says read.

## Numbers

| | mistune | bottle | pflag | toml | node-semver | all |
|---|---|---|---|---|---|---|
| Language | Python | Python | Go | Go | JavaScript | |
| Commit | f7ec702edf | 4bf4816ab2 | e062cfe08b | d733fc535e | 10745038c1 | |
| Non-merge commits | 821 | 1697 | 321 | 444 | 559 | 3842 |
| Look like a fix (any mark) | 246 | 492 | 89 | 123 | 134 | 1084 |
| Candidates after the filters | 202 | 337 | 57 | 101 | 93 | 790 |
| Undo cleanly | 23 | 47 | 23 | 21 | 24 | 138 |
| Undo changes nothing | 0 | 2 | 1 | 2 | 0 | 5 |
| Fixes replayed | 11 | 12 | 12 | 12 | 12 | 59 |
| Do not build | 0 | 0 | 1 | 1 (tests only) | 0 | 2 |
| Caught | 6 | 6 | 8 | 6 | 8 | 34 |
| Missed | 4 | 6 | 3 | 5 | 4 | 22 |
| Unclear | 1 | 0 | 0 | 0 | 0 | 1 |

The replayed fixes are spread evenly over the clean ones, up to 8 with a test and 4 without. The clean project ran twice before. mistune took 14 runs, because three fixes ran twice.

Age decides whether a fix undoes: 87 of 174 candidates (50%) from 2024 or later are clean, and 51 of 616 (8%) older ones.

### The known answer: 39 fixes that also changed a test

| Outcome | Count | Why |
|---|---|---|
| a test the fix changed, or that reads the fixture it changed, fails | 28 | holds |
| only another test fails | 2 | bottle 03f2a82ade brings back a Python 2 idiom; toml b26d9c3087 panics, so Go stops before it names a test |
| tests do not compile | 1 | toml 6a671b23e8 renamed a public method |
| missed, no behaviour in the source part | 5 | bottle 62ca0c3198 (address in a docstring), pflag 02fbac80fe (lint), toml 8685fbaa86 (go fix), toml 211c91562a (typos), node-semver fcafb61ed5 ('use strict') |
| missed, tests skipped | 2 | bottle fbd79b7c36 and 3e84344298 need Jinja2 or Mako, which are not installed |
| unclear | 1 | mistune 2b04d7ba34, a quadratic scan: its own timing test failed in one run of two |

Without the 5 that change nothing, the 2 skipped and the unclear one, all 31 are noticed, one of them by the compiler.

### Fixes that changed no test: 20

4 caught, 1 does not build, 15 missed. Four misses are real holes. We ran today's code and the undone code on one input each and the answers differ: mistune 87c091f3cc and a728952892, bottle 16e0b10bc8 (NameError), toml c320c2d097 (rejects valid U+FFFD). Nine bring no bug back on this machine: speed, lint, a debug text, Python 3.8, 32-bit only. Two are open: bottle c65347fb43 and a544c1cb8b.

## The rules

**What marks a fix.** One of these, on non-merge commits:

- the subject has the word fix, fixes, fixed, fixing, bug, bugs, bugfix or hotfix. This includes `fix:` and `fix(scope):`.
- the message has `fixes`, `closes` or `resolves` before an issue number or address. toml needs this: 56 of its 101 candidates have no other mark. It also lets in some features.

Drop subjects that start with Revert, or with docs:, test:, ci:, chore:, build:, style: or refactor:. Also drop subjects with typo, spelling, lint or doc words. That last filter was not on in the replays. On the 138 clean ones it drops 12, none of them a behaviour fix, but we chose the words on the same data. Do not drop on the word test: it loses toml c320c2d097 and 6e96069946, which are real.

**What is a test file.** Split the path at `/ . _ -`. It is a test if one part is test, tests, testing, testdata, spec, specs, fixture(s), snapshot(s) or conftest. Folders that start with a dot are never tests: `.github/workflows/tests.yml` made mistune c9f1a54e8d look tested. Fixtures must count: mistune and node-semver keep many cases there.

**What is source.** A file with a known code extension that is not a test and not under a dot folder, docs, examples, benchmarks or vendor. This alone leaves out docs, lock files and dependency-only commits, 389 marked commits in eight projects. No separate rule is needed.

**Whitespace and comments.** Must be left out, or they count as misses. `git diff -w --ignore-blank-lines -U0` and dropping comment lines removes 38. Docstrings and trailing comments get through.

**Merge commits.** Leave them out with `--no-merges`. The commits inside are listed anyway. The cost: in eight projects 362 of 1104 merges mention a fix, and for 173 of those no commit inside is a candidate. Not replayed.

**Clones.** A full clone is needed.

- A shallow clone shows its last commit as one that adds every file, and that commit has no parent. Refuse when `git rev-parse --is-shallow-repository` says true.
- A clone with `--filter=blob:none` lists commits but must fetch the contents, so it fails without network.
- `git clone --local` of a full clone takes half a second and carries the whole history.

## Which git command

Clean undos in eight projects (these five, sqlparse, python-tabulate, cJSON), 1238 candidates:

| Command | Clean | Note |
|---|---|---|
| `git apply -R` | 179 | wants the same lines around the change |
| `git apply -R --3way` | 243 | **use this** |
| `git revert --no-commit` | 182 | 65 more conflict only in tests or docs, which we do not want to undo anyway |
| `git merge-tree --write-tree --merge-base=FIX HEAD FIX^` | 247 | follows renamed files, but needs more steps for 4 more fixes |

```sh
git diff --binary --full-index FIX^ FIX -- SOURCE_FILES | git apply -R --3way
git reset -q      # --3way also stages the change
```

A conflict exits 1, leaves conflict markers in the file and shows as `UU` in `git status --short`. Then run `git reset --hard` and count it as skipped. If any source file conflicts, skip the whole fix. An undo that exits 0 and changes nothing is also skipped.

## What broke

- **Flaky checks look like catches.** mistune has timing tests that fail under load. Under unittest the clean project passed twice, and with pytest it failed twice, with different tests each time. Two fixes that change no behaviour (c9f1a54e8d, f86ad483af) were "caught" only by these. They count as missed above. Two clean runs are not enough to find such tests.
- **The runner decides what is seen.** mistune 18af19b4a3 was missed with unittest, which ignores pytest functions without a word. With pytest 31 tests fail.
- **A missing module in JavaScript is a caught fault, not a build failure.** node-semver 69b305d8a2 removes a file that a test loads.
- pytest is not on the package index here. The pyenv Python 3.13.6 already has it. sqlparse and tabulate were surveyed only, before we found that. cJSON also surveyed only.

## What it means for version 1

1. List non-merge commits, newest first. Keep the marked ones that touch source after the filters.
2. Undo with `git apply -R --3way`. Skip conflicts and empty undos, and print how many.
3. Run the checks as for a planted fault. Use the same rule for "does not build".
4. Report two numbers: fixes that changed a test, and fixes that did not. Call a miss "not noticed", show its diff, and never call it a hole.
5. Count a catch only if a check fails that is not known to be flaky. Run the clean project again after a catch by one check alone.
6. Report skipped tests, because they explain misses.

## To measure again

Clone at the commits above. Undo with the two lines above. Each run uses `sandbox-exec` with the containment profile, HOME and TMPDIR in the box, and a limit of 400 seconds (none was reached).

```sh
python3 -m pytest -q -rfE --tb=line -p no:cacheprovider tests    # mistune, PYTHONPATH=src
python3 -m unittest discover                                      # bottle
go test -p 2 -count=1 ./...                                       # pflag, toml: GOCACHE and GOPATH in the box, GOTOOLCHAIN=local
node node_modules/.bin/tap --no-coverage --no-check-coverage -R tap -j2   # node-semver
```

node-semver first needs `npm install --ignore-scripts --no-save tap@16`, outside the sandbox. mistune's first pass used `python3 -m unittest discover -t . -s tests`; only 18af19b4a3, c9f1a54e8d and 2b04d7ba34 ran again with pytest.

Replayed, with a test: mistune 847d51a913 18af19b4a3 4a382986bf 278640ef9b 2b04d7ba34 1141eecfcd bd90e44f9a. bottle 4bf4816ab2 457a8fa82f 62ca0c3198 7a53615efc 72f6a4b9ba 03f2a82ade fbd79b7c36 3e84344298. pflag 8e54a6e31f 18596facc0 94532081e2 2d401c74a5 94000cccd7 ed81e5b5da 02fbac80fe 13e924deb5. toml 6a671b23e8 8685fbaa86 75a4f17a6d 211c91562a 0e879cbdab 6e96069946 4272474656 b26d9c3087. node-semver 69b305d8a2 046da7f527 17aa702d91 a29faa5f33 fcafb61ed5 8a34bdecc7 cc6fde2d34 4ceca76729.

Replayed, without a test: mistune c9f1a54e8d 87c091f3cc a728952892 f86ad483af. bottle c65347fb43 ca6762c559 a544c1cb8b 16e0b10bc8. pflag 70f7745f3f 6404d82096 7b587c595d 9edfc8d416. toml c320c2d097 f3633f4f90 e77aa905b8 db5304abf5. node-semver 6466ba9b54 ac9b35769a 61e6ea1e9b 3f222b1440.
