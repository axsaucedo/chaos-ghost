# Learnings: planting and per-check

- 2026-12-24. A build command for the product alone is not enough. Two of 11 faults in Go that did not build broke only the tests.
- 2026-12-24. More than a third of the places in cram are docstrings. A fault there says nothing about the product, and a doctest that catches it is the check itself being changed.
- 2026-12-24. Build caches need a whole second between a run and the next write. A wait measured from the old file's own time let make keep an object built from the fault.
- 2026-12-24. Ending the process group leaves a child that started its own session. Its working directory gives it away, its command line does not.
- 2026-12-24. The same clean suite took 8 s and 296 s within ten minutes on a loaded laptop. A time limit taken from the clean run is only a guess there.
- 2026-12-24. The project under test can be a part of the runner. pytest imports iniconfig, so a fault there stops pytest.
- 2026-12-24. `cargo test` skips the doc tests after a failed unit test, so a check that never catches anything may only never have run.
