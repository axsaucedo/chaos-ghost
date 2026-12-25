# Learnings: the walkthrough

- 2026-12-25. A worker who had not seen the project followed the page from a fresh clone in 8 minutes. All 17 steps gave the numbers of the page. It found ten places to mend, and all are mended.
- 2026-12-25. The worst was in the first block. A plain zsh does not read `#` as a comment on the command line, so `make setup  # one second` fails, and `demo.sh # two seconds` makes a folder named `#`. No command in the page has a comment behind it now. The author did not see it, because his commands ran in scripts, where a comment is one.
- 2026-12-25. The other nine: a command under the words "no new command", what to do when git refuses to switch, runs without a report leave no line in the record, a way to look for a folder left behind, what a repeated step does to the numbers, what `make setup` really looks for, that checks can read other files and that `--setup` has the network, what `pictures.sh` makes new, and "big" for figures that are bold.
- 2026-12-25. The script that takes the pictures hung for 19 minutes on its first one. It led a terminal session, and macOS gives an endless end of file when the leader ends. That trap was in our own notes about the look, and I had not read them again.
- 2026-12-25. Fixed dates in the demo's commits and ids made from the text of a fault give the same numbers and the same ids on each machine, so a page can print them.

- 2026-12-25. The owner could not run the demos easily, because their paths were relative. Each path is absolute now, and `PYTHONPATH` in front of the command says where the program is. Its commands do not get that variable, so it changes nothing in a run.
- 2026-12-25. Absolute paths alone were not enough: steps 6 to 17 also needed what an earlier step had done to the shop. Now each block makes the demo itself, in under a second. Repeating a step and skipping one are safe too.
- 2026-12-25. A second worker pasted every block into its own new shell in `/`, in mixed order. All of them worked, and three sentences were mended that no longer fitted. `make test` was only started and stopped, not run whole.
