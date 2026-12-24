# Forbidden dependencies

What this project may not borrow, so the run cannot import the hard part instead of building it. The run fills this in during research, before the first feature, and `make lint` enforces it.

- Anything outside Python's standard library, in the product and in its checks.
- The tools that plant faults, as a dependency, a copy or a program that the product starts: mutmut, cosmic-ray, mutatest, mutpy, cargo-mutants, universalmutator, mewt, necessist, mutahunter, Stryker, go-mutesting, gremlins, PIT.
- A model that writes faults or judges misses.

A tool from the second line may be run beside ours as a reference, in a check only.
