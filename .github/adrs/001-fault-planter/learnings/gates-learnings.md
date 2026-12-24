# Learnings: gates

- 2026-12-24. Gate 1. 13 of the 16 holdouts for intents 1, 2, 3, 8 and 12 pass. The other 3 need check names (phase 2) or the budget (phase 4), and show no wrong outcome. The holdouts always pass `--record`, so until phase 4 they run on a scratch copy whose parser ignores that option.
- 2026-12-24. The holdout worker had to guess at four points that the ADR left open. They are now written there, because a builder judged by an unwritten rule can only fail by luck.
- 2026-12-24. A holdout worker can prove its checks before the program exists: it wrote a throwaway stand-in, saw all 35 pass, and put 11 errors into it, of which 10 were noticed.
- 2026-12-24. A project with a folder named `test` needs `.PHONY: test`. Without it `make test` does nothing and passes.
- 2026-12-24. Gate 2. make test 38 of 38, holdouts 22 of 23 in 11 minutes, the last one waits for `--budget`. The holdouts found no defect in phase 2.
- 2026-12-24. First real runs, small samples: go-humanize 7 of 9, heck 4 of 5, cram 3 of 6 although its `interactive.t` always fails here. The miss in heck, `src/lib.rs:142`, is one that the spike had found with other code. Plain `go test` names only failing checks, so the checks that never catch one cannot be listed, and the report did not say so.
- 2026-12-24. Gate 3. make test 49 of 49, holdouts 26 of 27 in under 10 minutes, the last one waits for `--budget`. The holdouts for past bugs and branches passed on their first run.
- 2026-12-24. Gate 4. make test 61 of 61, holdouts 35 of 35 in 10 minutes, for the first time without a scratch copy. The holdouts found no defect in any phase, while a tester with real projects found three wrong numbers in half an hour. Checks written from the intents miss what nobody thought of, such as a `make test` that does nothing.
- 2026-12-24. `make holdout` was broken from its first day. Every gate had called unittest directly, so nobody ran the target. Run a command the way its user will.
- 2026-12-24. Gate 5, first try. make test 69 of 69, holdouts 23 of 35. The new rule for a `make test` that does nothing also stopped every project whose checks pass without a word, because the sandbox makes Apple's make print one line about its cache. Our own checks all use make files that print something. The holdouts use quiet ones, and so found the only defect they found in this run, before it reached main.
