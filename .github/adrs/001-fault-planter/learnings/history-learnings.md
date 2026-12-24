# Learnings: history

- 2026-12-24. A replay that is "caught" can be a flaky test. Two mistune fixes that change no behaviour were caught only by timing tests under load, after two clean runs had passed.
- 2026-12-24. A replay that is "missed" often brings no bug back. Of 22 misses, 14 change nothing a test here could see. Four were shown to be real by running the code.
- 2026-12-24. Skipped tests hide past bugs without a word: bottle without Jinja2, and pytest functions under unittest.
- 2026-12-24. Old fixes rarely undo: 50% of those from 2024 or later, 8% of older ones. Start from the newest.
- 2026-12-24. A path rule that looks for the word test also matches .github/workflows/tests.yml. Folders that start with a dot must be left out first.
- 2026-12-24. The package index here has no pytest, but the pyenv Python 3.13.6 already carries it. Look at what is installed before giving up on a project.
