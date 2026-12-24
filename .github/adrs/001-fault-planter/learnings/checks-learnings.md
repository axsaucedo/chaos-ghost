# Learnings: checks

- 2026-12-24. One check can have two names: a Go parent and its subtest, a node suite and its test, a unittest check and its docstring. A flaky one then never catches alone, and ADR-001 would not run the fault again. So a fault runs again until one of the checks that caught it has three confirmed catches, not only when one check is alone.
- 2026-12-24. A name that is missing from the second run does not always mean that the check passed. If the runner names passing checks, the check was not reached, and it is neither confirmed nor flaky. If the runner names only failures, a missing name means passed.
- 2026-12-24. A failure without a name is never trusted, so every "check unknown" costs a second run. C projects pay twice for each catch.
- 2026-12-24. A flaky check that fails twice in a row for a fault and passes in all clean runs still gets the catch. Only a later disagreement takes it back. Tried with fixed run numbers.
- 2026-12-24. A named check that fails counts even when the command ends with 0, as ADR-001 words it. This is right for `go test | tee log`. A TAP line `not ok 3 # TODO` is no failure by the TAP specification, but counts as one here. It is then always failing on the clean project, or a false catch if a fault causes it.
- 2026-12-24. The caught count goes by name only. If two commands name the same check, a catch in one counts for both.
- 2026-12-24. Closing the whole main checkout would also close its `.venv`. Only entries at its top that git does not ignore are closed. Source that git ignores there can still be read, and so can other linked worktrees.
- 2026-12-24. A bare repository in `.git` lists its folder as the main worktree, followed by the word bare. It has no checkout to close.
- 2026-12-24. Lines of 5,000 characters or more are not searched for names, because a fault can print one endless line.
