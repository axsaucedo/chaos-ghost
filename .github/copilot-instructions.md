# Working in chaos-ghost

A tool that plants small known faults in a copy of a project and counts how many the project's own checks catch. The program is the Python package `fault_planter`: standard library only, macOS only.

## Architecture

- `adrs/` is the current architecture and the single source of truth. Read `adrs/README.md` first.
- A change that alters a decision updates its file in `adrs/` in the same change, and the commit or pull request names the file and decision.
- If `adrs/` disagrees with the code, the code wins: fix the file in the same change.

## The parts

- `fault_planter/` - the program. `__main__.py` is a run from top to bottom. `running.py` is the copy and the sandbox, `faults.py` the edits, `naming.py` the reading of runner output, `history.py` past fixes, `reporting.py` and `drawing.py` what is printed.
- `tests/` - the checks. `holdout/` - checks written apart from the code. `examples/` - tiny projects that the checks plant faults in.
- `docs/walkthrough/` - the scripts that draw the pictures of `WALKTHROUGH.md` and the films in `docs/`.
- `.github/adrs/` - the design record of the first build. `tests/test_names.py` reads the recorded outputs in it, so do not move them.

## Commands

Run everything through `make`, which lists the targets.

- `make lint` and `make test` before a commit. `make test` takes five to ten minutes, so while you work run a part: `python3 -m tests NAME`, where NAME is a part of the names of the checks.
- `make holdout` after a change to what a user sees. It takes 10 to 15 minutes.
- `make look` draws a recorded run. `make pictures` and `make film` after a change to what is printed.

## Rules

- **Keep it simple.** The simplest thing that works. Fewer files and fewer lines win.
- **The working copy of a user never changes.** Everything of theirs runs in the copy, inside the sandbox. A change to `fault_planter/running.py` comes with a check of containment.
- **Plain output stays plain.** A pipe, `--json` and `NO_COLOR` get no escape codes. `holdout/plain/` holds the bytes.
- **Checks come before features.** A feature arrives with checks that fail before it and pass after. A check starts the real program from outside.
- **Every check names its source of truth** in `source`: `real program`, `recorded`, `specification` or `own rule`. Prefer the first three.
- **Never weaken, skip or delete a check to make it pass.**
- **Do not read or edit `holdout/`** while you build the feature it checks.
- **Dependencies.** `FORBIDDEN.md` lists what may not be used. `make lint` reads the list from that file.
- **Temporary files** go in `./tmp`, which git ignores.
- **Never show secrets.** Do not print or list environment variables, tokens or credential files.
- **Commits.** Small, one logical change each, with a conventional subject and a body that says why and how it was verified.
- **Writing.** Short plain sentences, straight quotes, no emojis, no hard-wrapped Markdown. Code comments say why, not what.

## Agent instruction files

`.github/copilot-instructions.md` is the one real file. `CLAUDE.md` and `AGENTS.md` at the root are symlinks to it. Only ever edit the real file.
