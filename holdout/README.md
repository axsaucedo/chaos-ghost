# Holdout checks

These checks stand for the owner's intent. A separate worker wrote them from the 12 intents in the research page and from ADR-001 and ADR-002, before the tool existed and without seeing its code.

**Whoever builds the tool does not read, list or edit this folder.** The orchestrator runs it at each gate and tells the builder only which intent fails and how the program behaved.

Run all of it from the top of the repository with `python3 -m unittest discover -s holdout`. Run the intents built so far with `-k`, for example `python3 -m unittest discover -s holdout -k test_intent_01 -k test_intent_02`.

`lab.py` builds tiny projects, starts the tool from outside and repeats its faults by hand in a fresh copy, inside `sandbox-exec`. `test_holdout.py` holds the checks. The `source` of each class says where the expected answers come from: "real program", "recorded" or "own rule". The checks need macOS, git, make and cc. `test_look.py` judges the look of ADR-003 on a real pseudo-terminal, `Screen` in `lab.py` reads what a terminal would show, and `plain/` keeps what the tool printed at 78bbabf, before any of it was drawn. That recording is only made again when ADR-002 changes. Temporary files go to `tmp/` and are removed. On a loaded laptop the whole folder takes 10 to 15 minutes, because each fault waits for the next whole second and runs real commands.
