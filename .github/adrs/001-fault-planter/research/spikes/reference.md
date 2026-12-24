# Spike: reference

**Question.** Are the things we take answers from right in the cases we use: the projects' own checks, git, and mutmut?

**Answer.** The projects' own checks: yes, on three projects, once a check that always fails on this Mac is set aside. git: no, not alone. It misses 14 of 25 changes, and `git diff` itself writes to the repository. A 10-line walk of the tree sees 24 of them. mutmut: **not measured**, it could not be installed.

Everything below is measured on 2026-12-24 on macOS, unless it says otherwise. The machine is heavily loaded (load average 100 to 220 on 10 cores), so times are upper bounds and not a basis for estimates.

## Clean projects

Each project runs five times in the sandbox and once outside it, each time in a fresh copy with its own HOME and TMPDIR.

| Project | Commit | Command | Checks named in the output | Result, all six runs | Sandboxed, seconds | Outside, seconds |
|---|---|---|---|---|---|---|
| jsmn (C) | `25647e6` | `make test` | 4 programs, 16 unnamed tests in each | exit 0, all agree | 1.5 to 2.5 | 2.1 |
| gorilla/mux (Go) | `db9d1d0` | `make test` | 347, subtests included | exit 0, all agree | 18 to 47 | 70 |
| cram (Python) | `d245cca` | `make quicktest TESTOPTS=-v` | 11 files | exit 2, all agree: 7 pass, 1 fails, 3 skip | 11 to 52 | 24 |

- The sandbox changes no result. It adds a harmless `xcrun` cache warning to the C output.
- cram's `interactive.t` fails every time. macOS `patch` prints `patching file 'examples/fail.t'` with quotes and the check expects none. This is a steady failure and not a flaky one.
- cram uses `quicktest` and not `make test`, because `make test` needs `coverage`, which could not be installed. Its `pep8.t`, `pyflakes.t` and `dist.t` skip for the same kind of reason.
- An earlier round with a limit of 90 seconds timed out in 4 of its 5 sandboxed cram runs. With a limit of 400 seconds none of six did. The load caused it, not cram.

To measure again: clone from github.com at the commit, copy the clone into `BOX/src`, and run this from there:

```
sandbox-exec -D BOX=$BOX -f p.sb make test
```

with only these variables set: HOME and TMPDIR inside BOX, LANG, GOTOOLCHAIN=local, and a PATH with Homebrew and the system folders. jsmn and mux have no dependencies to fetch. Go puts its caches under HOME. Start it in its own process group with stdin closed, and end the group afterwards.

## git as the witness

One repository with a submodule, a linked worktree, and staged, unstaged, untracked and ignored content. It is built afresh for each change. Each cell says whether the output differs before and after. `diff` is `git diff` or `git diff HEAD`. `tree` is the walk below, over everything including `.git`.

| Change | status | diff | stash list | status --ignored -uall | tree |
|---|---|---|---|---|---|
| tracked file edited, also when size and mtime are kept | yes | yes | no | yes | yes |
| edited and staged | yes | yes | no | yes | yes |
| edited, marked assume-unchanged | **no** | **no** | no | **no** | yes |
| already edited file edited again | **no** | yes | no | **no** | yes |
| new file | yes | no | no | yes | yes |
| existing untracked file edited | **no** | **no** | no | **no** | yes |
| ignored file edited | **no** | **no** | no | **no** | yes |
| ignored file added | **no** | **no** | no | yes | yes |
| execute bit | yes | yes | no | yes | yes |
| other mode bits | **no** | **no** | no | **no** | yes |
| symlink target | yes | yes | no | yes | yes |
| mtime only | **no** | **no** | no | **no** | yes |
| empty directory | **no** | **no** | no | **no** | yes |
| extended attribute | **no** | **no** | no | **no** | only with ctime |
| edit or commit in a submodule | yes | yes | no | yes | yes |
| stash made and applied again | no | no | yes | no | yes |
| commit | yes | yes | no | yes | yes |
| branch, config or hook added, worktree added | **no** | **no** | no | **no** | yes |
| commit in a linked worktree | **no** | **no** | no | **no** | yes |
| edit in a linked worktree | **no** | **no** | no | **no** | **no**, it is another folder |

Counted one by one that is 25 changes. status, diff and stash list together miss 14. The tree with ctime misses one, the edit in a linked worktree, which is outside the folder.

The smallest addition is this. Compare the result before and after:

```python
def tree(root):
    seen = {}
    for d, ds, fs in os.walk(root):
        for p in [d] + [os.path.join(d, n) for n in fs + [x for x in ds if os.path.islink(os.path.join(d, x))]]:
            s = os.lstat(p)
            body = os.readlink(p) if stat.S_ISLNK(s.st_mode) else hashlib.sha256(open(p, 'rb').read()).hexdigest() if stat.S_ISREG(s.st_mode) else ''
            seen[os.path.relpath(p, root)] = (s.st_mode, body, s.st_mtime_ns, s.st_ctime_ns)
    return seen
```

It takes 0.02 seconds on the mux clone, 74 entries.

**Looking with git changes the repository.** After a file's mtime changes, `git status` and `git diff` rewrite `.git/index`. `GIT_OPTIONAL_LOCKS=0` stops this for `git status` but **not** for `git diff`. `git -c diff.autoRefreshIndex=false diff` stops it there. My first table was wrong because of this: the walk seemed to see an extended attribute, and it had only seen the index that my own `git diff` had rewritten.

## Ways to make a copy

| Way | Source after copying | Source after a commit and gc in the copy | Carries uncommitted, untracked and ignored files |
|---|---|---|---|
| `git worktree add` | **changed**, 11 entries in `.git` | **changed** | no |
| `git clone --shared` | same | mtime of 5 objects | no |
| `git clone --local` | same, but its objects gain hard links | mtime of 5 objects | no |
| `git clone --no-hardlinks` | same | same | no |
| `cp -Rp`, `cp -Rpc`, `shutil.copytree(symlinks=True)` | same | same | yes, all |

"Same" compares content, mode and mtime of every entry, `.git` included.

**One trap.** If the source is itself a linked worktree, its `.git` is a file with an absolute path to the real repository. A commit in a plain copy of it then changes the real repository (measured, 11 entries). The sandbox refuses that write, and git fails with exit 128. Leaving `.git` out and running `git init` in the copy leaves the source alone. The submodule in the test uses a relative path and has no such problem.

## A second opinion from mutmut

**Not measured.** The configured package index offers no version of `mutmut`, `coverage` or `pytest`. A script that named public PyPI instead was blocked by the permission system, so no other route was tried. No claim about mutmut is confirmed here, and there is no tested way to run it live.

What is needed: someone who may choose the index installs `mutmut` and `pytest` into a virtual environment under `./tmp`. Then plant in one tiny module with a well tested function and an untested one, in the sandbox, and see whether the misses are in the untested one.

## What it means for version 1

- Copy with `shutil.copytree(symlinks=True)`. Do not use `git worktree add`, although the research page suggests it.
- When `.git` is a file with an absolute path, leave it out and run `git init` in the copy.
- The witness is the walk, before and after. git status and diff are for telling the user what changed, with the two settings above.
- Run the clean project several times and set aside checks that fail every time, by name, in the report. Exit status alone is not enough: clean cram already exits 2.
- Take the timeout from the clean run with a wide margin, and run a timed-out check again before it counts.
- Start checks with a short, explicit list of variables, so that no token of the owner reaches a check.
- The second opinion cannot be a standing check until mutmut can be installed. Examples with known holes, written by us, are the fallback, and their source of truth is only our own rule.

## Not checked

`make test` of cram with coverage, hard links and access lists as changes, large repositories, and any time on a quiet machine.
