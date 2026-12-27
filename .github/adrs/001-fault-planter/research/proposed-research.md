# Proposed research

## The question

What is the smallest tool that plants one small fault at a time into a copy of any project with a `make test`, and says truthfully how many faults the project's own checks catch, which check caught which, and whether today's checks would notice the project's own past bugs?

The research page that came before gives the features, the defaults and the prior art. It is desk research plus one rough 45-line version run on cram. The spikes below test the claims that version 1 rests on. The page and its scripts are not in this repository, so the cram figures are to be measured again and not trusted.

## What is not open

Python standard library only. Faults are edits to lines of text. The tool works in a copy. No model writes faults. Nothing runs on phactory or on the owner's repositories.

## Spikes

Each spike is throwaway code under `./tmp`, one result file under `research/spikes/`, and a few numbers that a second person can measure again from the commands in the file.

0. **containment**, before any fault is planted: show on this Mac that a check run in a copy, with a throwaway HOME and TMPDIR, cannot write outside the copy, reach the network or signal a process it did not start (try `sandbox-exec`), using a harmless script that attempts each. If it cannot be contained, record that and plant only in projects whose code neither deletes nor sends.
1. **reference**: are the things we take answers from right in the cases we use? Three references. The projects' own checks: run each clean project five times and record whether the results agree. git: does a comparison before and after see every kind of change to a working copy, including ignored files, new files, file modes and links, and what must be added where it does not? mutmut, in a virtual environment under `./tmp`: on one small project with one function that no test touches, does it report its misses there?
2. **planting**: do line-based text rules work across three languages? On cram for Python, measuring the page's figures again, and on one small public project each in Go and one of Rust, JavaScript or C: how many places for a fault, what share does not build, how long does one fault take, and what does a planter that reads only text get wrong (comments, strings)? How can "does not build" be told from "caught" without knowing the language? Plant at most 30 faults per project, one suite at a time. Give each run a timeout taken from the clean run, end the whole process group, confirm that nothing survives, and say whether a timeout counts as caught, reported apart.
3. **per-check**: how can the tool learn which check caught a fault? Collect the real output of `make test`, passing and failing, from projects using different runners (pytest, unittest, go test, cargo test, TAP, cram). Which few formats cover them, what does each say when the build breaks or the runner stops early, and what is the honest fallback when none matches?
4. **history**: can a past fix be undone in today's code? First use fixes that also changed a test: undo only the source, and today's version of that test should fail. That is the known answer. Report these apart from fixes that changed no test, where a miss may mean that the undo brought no bug back. On at least three public projects with a real history: how many commits look like fixes, how many of them still undo cleanly in the source while today's tests stay as they are, and how many do today's checks notice? What marks a commit as a fix, and what is a test file, without a rule per project?

Spikes 2 and 3 share the same clones and go to one worker, so three workers run at once, after spike 0.

## When it is enough

Another round is needed only if a finding leaves one of these undecided: how a check is named, how an invalid fault is recognised, how the copy is made safe, how a past fix is undone.
