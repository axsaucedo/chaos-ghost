# Spike: planting

**Question.** Do text rules plant useful faults in three languages, and how can a fault that does not build be told from a caught one without knowing the language?

**Answer.** Text rules work. A separate build command that runs before the checks, and that **also builds the tests**, sorted every fault correctly. Without one, say so in the report and do not guess. Everything here is measured on 2026-12-24 unless marked otherwise, with the laptop under heavy load (load average 100 to 230 on 10 cores), so the times are upper bounds.

## Numbers

30 faults each, seed 1, one at a time, in the sandbox from [containment.md](containment.md).

| | cram, Python | go-humanize, Go | heck, Rust |
|---|---|---|---|
| Commit | d245cca | 40bf541 | 1facf09 |
| Places found by text rules | 802 | 1,056 | 63 |
| Caught | 19 | 17 | 22 |
| Missed | 8 | 2 | 2 |
| Not valid | 3 | 11 | 6 |
| Timed out | 0 | 0 | 0 |
| Caught, of the valid | 19 of 27 | 17 of 19 | 22 of 24 |
| Check, median and longest | 12.4 s, 51 s | 0.9 s, 1.6 s | 1.0 s, 19.5 s |
| Build with tests, median | 0.4 s | 1.9 s | 1.2 s |

The faults are operators, true and false, numbers plus one, and removed statements. A removed statement becomes `pass` in Python and an empty line elsewhere. The sample leaves out lines that start with a comment mark. cram runs without `interactive.t`, which fails here on the clean project. In heck a caught fault is quick, because cargo skips the 16 slow doc tests once a unit test fails.

This does not repeat the research page's cram figure (57 of 77, 544 places). The rules and the sample differ, and 5 of our 8 misses only change a docstring.

## Valid or caught

The truth here is whether the code and its tests build.

| Way | Of 20 not valid, found | False alarms in 70 valid |
|---|---|---|
| Build command, tests included: `python3 -m compileall -q cram`, `go test -run '^$' ./...`, `cargo test --no-run` | 20, by definition | 0 |
| Build command, product only: `go build ./...`, `cargo build` | 18 | 0 |
| Syntax check of the file: `ast.parse`, `gofmt -e`, `rustfmt` | 5 | 0 |
| Reading the output for `SyntaxError`, `[build failed]`, `could not compile` | 20 | 0 |

- A syntax check is not enough. In Go it found none of 11, because removing `escaped := false` leaves good syntax and an unknown name.
- `go build` misses 2 of 11. `EByte = PByte / 1000` builds, but a constant in the tests then overflows.
- Reading the output looks perfect, but the patterns were written after seeing this output, so it is no fair test. It breaks when a runner words it differently, or when a test prints such a line itself.
- The build command also saves time: a fault that does not build needs no check run.

**What we recommend.** One table with a row per file extension: comment mark, what a removed statement becomes, default build command. `--build CMD` overrides the last. Run it on the clean project first. If it fails there, or there is none, count every failure as caught and print "faults that do not build are counted as caught, give --build". Python needs one more word: a removed line that causes a `NameError` still compiles, and counts as caught.

## Comments and strings

Every place, sorted by a real tokenizer (Python's `tokenize`, `go/scanner`) and for Rust by a small regex.

| | cram | go-humanize | heck |
|---|---|---|---|
| Code | 478 | 802 | 45 |
| Docstring | 290 | - | - |
| Comment | 1 | 196 | 18 |
| String | 33 | 58 | 0 |

- **Python docstrings are the real problem.** They hold 36% of all places in cram. Of the 12 in the sample 5 were missed, 5 were caught only because they were doctests, and 2 broke the file. None says anything about the product.
- Go import lines look like statements. Removing one never builds.
- Rust keeps its tests in the same file. The planter has to stop at `#[cfg(test)]`.
- A text rule of about ten lines fixes most of it: skip Python lines between triple quotes, cut a line at a comment mark with an even number of quotes before it, skip Go lines that hold only a string. It drops all 290 docstring places in cram and 179 of 196 comment places in go-humanize, at the cost of 10 code places. What stays is Go's `/* */` blocks. Plain strings stay in on purpose: a wrong message is a fair fault.

## Caches

An edit of the same size, then the original put back. "Wrong" means that the fault was not seen, or that the restored project still failed.

| | Old mtime kept | Written at once | Written in the next whole second |
|---|---|---|---|
| Python with `__pycache__` | wrong | wrong | right |
| Python, `PYTHONDONTWRITEBYTECODE=1` | right | right | right |
| cargo | wrong | right | right |
| make and cc (GNU Make 3.81) | wrong | right, by luck of the second | right |
| go test | right | right | right |

Before each write, for the fault and for the restore, wait for the next whole second:

```python
time.sleep(1 - time.time() % 1)
open(path, 'wb').write(data)
```

That costs at most two seconds a fault, needs no knowledge of the language and keeps the build cache warm. Waiting only until the clock passes the old file's own mtime is not enough: make then kept an object built from the fault, and the restored project failed. Never restore with a copy that keeps the old time. The 90 faults above were planted with that weaker wait. It is safe for `__pycache__`, cargo and go, and each project passed again at the end.

## Timeouts and leftovers

- Killing the process group is not enough. A child started in its own session survived, and searching for the box path in command lines did not find it. `lsof -u UID -a -d cwd -Fpn`, filtered on the box path, found it in 0.3 s. End those processes too, after every run. A child that also changes to a folder outside the box would still escape.
- The clean cram run took 8 s, then 296 s and 181 s under load, then 9 s. A limit from the clean run was therefore 25 minutes. So: 5 times the slowest clean run plus 10 s, run a timeout a second time with double the limit, and report timeouts apart from caught. No planted fault hung, so the second run was not exercised.

## What each language needed in the sandbox

- Python: the real `~/.pyenv/versions/3.13.6/bin` in PATH, not the shim.
- Go: `GOPATH` and `GOCACHE` in the box, `GOTOOLCHAIN=local`, `GOPROXY=off`.
- Rust: the real toolchain `bin` in PATH, not the rustup shim, `CARGO_HOME` in the box, `CARGO_NET_OFFLINE=true`. The 1.95.0 toolchain folder here has no `cargo`, so `stable` is used, which is also 1.95.0.
- `make` and `cc` print a harmless line about the `xcrun` cache.

## Measure it again

Clone the three commits above and run in the sandbox:

```sh
PYTHON=python3 PYTHONPATH=$PWD scripts/cram tests/[!i]*.t   # cram
go test -p 2 ./...                                          # go-humanize
cargo test -j 2 -- --test-threads=2                         # heck
```

The planter itself was throwaway and is not kept, so the exact sample cannot be drawn again. Single results can. In go-humanize change `PByte * 1000` to `PByte / 1000` in the line for `EByte`: `go build ./...` passes and `go test -run '^$' ./...` fails. In heck, `src/lib.rs`, remove `break;` on line 156 or `mode = WordMode::Boundary;` on line 142: all checks pass.

We did not sort the misses into harmless and real.
