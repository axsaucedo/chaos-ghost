# The checks

Scope: `tests/`, `holdout/`, `examples/`, `FORBIDDEN.md`

The checks start the real program from outside, on small projects that they make in `tmp/`, and look at what it does. They are Python's unittest with the standard library only.

## Every check says where its answer comes from

Each class has a `source`: a real program run live (git, the shell, a test runner, the operating system), recorded data, a specification, or only our own rule. `python3 -m tests`, which `make test` runs, prints the count of each and fails when a check has none. It runs two checks at a time and prints TAP, so that the tool can name its own checks.

Why: a check whose answer we made up ourselves proves less, and the number of those should be seen.

## A catch is compared with the same edit made by hand

The first checks of a feature have the real thing in them: a real run, a real terminal, a real delete. Faults that the tool reports are repeated by hand in a fresh copy and must give the same outcome. The recorded outputs of runners that `tests/test_names.py` reads are in `.github/adrs/001-fault-planter/research/spikes/samples/`, each with its project, version and command.

## The suite runs inside the tool's own sandbox, and says what it skips

macOS refuses a sandbox inside another one. So the checks about containment are skipped when the suite itself runs under the tool, and `tests/common.py` counts them (`outside_only`). The checks of the look need a terminal, which the sandbox does not give out.

## The holdout checks are written apart from the code

`holdout/` holds checks that were written from the intents and the design, not from the code. Who builds a feature does not read or edit them. `holdout/README.md` says how they work. `holdout/plain/` keeps what the tool printed before anything was drawn, and the plain output must still be that, byte for byte.

Why: checks by the builder share the builder's misunderstandings.

## Nothing outside the standard library, and no other fault-planting tool

`FORBIDDEN.md` lists what may not be used, and `tests/lint.py`, which `make lint` runs, enforces it on imports and on names in strings.

Why: the hard part is built here and not imported.
