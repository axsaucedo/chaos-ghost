# Learnings: core

- 2026-12-24. Our own writes into the copy are not in the sandbox. A check can swap a source file for a link that points outside, and putting the file back would then write through it. So the old file is unlinked first, and a folder that became a link stops the run.
- 2026-12-24. A fault can print without end and fill the disk before the time limit. Output is cut at 64 MB and the run then counts as timed out. ADR-001 does not mention this.
- 2026-12-24. `git clone` does not bring `.git/info/exclude` along, so private ignored files became tracked. The file is copied by hand. The user's global ignore list is still ignored, as ADR-001 says, so files that only it names count as tracked.
- 2026-12-24. `git add -A` in a clone made with `--no-checkout` drops files that are tracked and also ignored. A `git reset` first fills the index and keeps them.
- 2026-12-24. The default build for Python compiles only the planted file. `compileall .` also reads an ignored `.venv` and test files that are broken on purpose, and then fails on the clean project.
- 2026-12-24. The default build for C is `make all`. Plain `make` runs the tests where `test` is the first target, and every catch would look invalid. A default build that fails on the clean copy is dropped with a note, but a `--build` that fails there ends with status 2.
- 2026-12-24. A removed `return` in C builds and gives a value that changes from run to run, so C keeps its returns. Go keeps `:=` lines and Rust keeps `let`, because removing them rarely builds.
- 2026-12-24. The real Go module cache is shared and read-only, so `--setup 'go mod download'` cannot fill it. Modules that are missing need `--env GOMODCACHE=` with a place that the copy can write. Not tried.
- 2026-12-24. For a linked worktree only that folder is closed to reading. An editable install that points at the main checkout would still test the main checkout, and every fault would look missed.
- 2026-12-24. Clean runs have no time limit until `--budget` exists in phase 4. A check that hangs on the clean project hangs the run.
- 2026-12-24. At a load average of 150 to 240 one empty command in the sandbox takes about a second, of which `lsof` takes 0.3 to 0.7. The suite took 356 s one check at a time and 178 s two at a time, at a lower load.
