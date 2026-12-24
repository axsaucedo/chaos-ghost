# Round 1 findings

Five spikes ran on 2026-12-24. No second round is needed: how a check is named, how an invalid fault is recognised, how the copy is made safe and how a past fix is undone are all decided.

**Held.** A sandbox contains a check. Three clean projects give the same result per check six times. Text rules plant faults in three languages. A fault is caught by a named check in all six runners tried. Old fixes undo in today's code, and the 31 with a usable known answer are all noticed.

**Broke, against the research page.**

- git is not enough to prove that a working copy is unchanged. It misses 14 of 25 changes.
- git worktrees are the wrong copy. Adding one changes the source.
- The cram figure of 57 of 77 cannot be repeated, because its script is not here. Our rules give 19 of 27.
- A missed past bug is weaker evidence than the page says. 9 of 15 misses among fixes without a test brought no bug back.
- mutmut could not be installed, so there is no second opinion.

**Open, and carried into the build.** Which misses are harmless is not known. Timing tests can pass several clean runs and then fail, so a catch by such a test can still slip through. All times come from an overloaded laptop.
