# Learnings: reference spike

- 2026-12-24. `git diff` writes to the repository it reads. It refreshes `.git/index`, and `GIT_OPTIONAL_LOCKS=0` does not stop it. `diff.autoRefreshIndex=false` does.
- 2026-12-24. A witness can disturb what it watches. The first table credited the tree walk with a change that only our own `git diff` had made. Measure each witness alone.
- 2026-12-24. A copy of a linked worktree still points at the real repository, so a commit in the copy lands there. The sandbox stops it.
- 2026-12-24. A fixed 90 second limit failed 4 of 5 clean cram runs under load. With 400 seconds none of six timed out.
- 2026-12-24. The configured package index has no `mutmut`, `coverage` or `pytest`. Dependencies cannot be assumed to be fetchable.
