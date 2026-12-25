# ADR-003: how it looks

Status: accepted, 2026-12-25. The owner asked for the look he builds for phactory, a purple neon, on everything this tool draws. The source is `docs/look.md` and `src/draw.rs` there.

## When it is drawn

The tool draws two things: the progress of a run on standard error, and the report on standard output. **Each is drawn only when its own stream is a terminal, `--json` is not given, `NO_COLOR` is not set and `TERM` is not `dumb`.** Otherwise it is plain text, byte for byte what it is without this ADR: no escape, no colour, no mark, no motion. Drawing changes no word of ADR-002: the same facts in the same order, only laid out. With `--json`, progress on a terminal is plain too. A variable that is set but empty counts as not set, for `NO_COLOR` as its convention says and for `PH_PANE`. Whether a terminal knows 24 bit colours is not asked.

The words of the plain report stay as they are when it is drawn, and so does their order, that of ADR-002. Text from outside, such as a source line, a commit subject or the output of a command, loses its own escapes, and a tab or another control character in it becomes a space. A letter that the locale cannot show is replaced and never ends the run, in plain output too.

## The colours

All are 24 bit, and no other colour is used.

| Use | Colour |
|---|---|
| what glows: the title, the lines, the filled part of a bar, the figures of the headline, in a pane of ph (`PH_PANE` is set) | 184,44,255. ph's shader finds exactly this one and lights it |
| the ground under a segment of neon | 55,13,77, the shader's second colour |
| the same things where there is no ph | they turn from purple 168,112,255 over blue 0,176,255 to hot pink 255,94,135 along the line, one turn in 56 cells, on the ground 55,13,77 |
| caught | green 41,201,121 |
| missed, not noticed, flaky | amber 251,183,41, because it needs somebody |
| timed out, always failing | red 255,85,85 |
| text of less weight: paths, ids, notes, invalid, harmless | grey 138,130,158 |

The turn of the three colours is closed, purple to blue to pink to purple, each step a straight mix. Ordinary text has the terminal's own colour. Bold is used, faint and reverse are not, since they change a colour. The title and the bars stand on the ground, and the empty part of a bar is only that ground. The turning mark glows.

Amber, green and red are used for states only, never for decoration. In a pane of ph nothing but the glowing things uses the neon colours, because the shader lights all that has them.

## The marks

phactory's, one for each state: `◐ ◓ ◑ ◒` turning five times a second for what runs, `●` caught, `▲` missed or not noticed, `✕` timed out or always failing, `○` harmless, `·` invalid or skipped, `?` flaky. The first of `LC_ALL`, `LC_CTYPE` and `LANG` that is set decides the locale. Where it is not UTF-8, or none is set: `* / - \`, `+`, `!`, `x`, `o`, `.`, `?`, lines of `-` and `|`, corners of `+`, and bars of `#` and `.`.

## The progress

One live line at the bottom: the turning mark, what runs now, a bar of the time used of the budget, and the count so far. It turns also while one check runs for minutes. Above it one line stays for each fault that is done: its mark, the outcome, `file:line` and the id; and for each past fix its mark, the outcome, the short commit and the subject. Clean runs and builds show only in the live line. No line is wider than the terminal, whose size is asked for each time.

The live line is gone when the run ends, also after an error, Ctrl-C, SIGTERM and SIGHUP, and the cursor is shown again. An error keeps its words, with a red mark before them, and wraps where it is too long. The other screen of the terminal is never used, since the report must stay in the scrollback.

## The report

A box with rounded corners has the name of the project's folder on its top line and the headline in it: the figures, the rate as a bar, and the past bugs as a second bar beside it, or under it where the terminal is narrow. The other counts of ADR-002 stand in the box too. Flaky and always failing checks come before the box. Then the misses, each with its mark, its place and two lines, the line before and the line after, in grey with the part that differs in ordinary text and bold. The past bugs not noticed follow in the same way, with their diffs. Then the checks, each with a short bar of what it caught. Then the notes in grey. One blank line stands between two parts, and nothing else is spaced out. No line is wider than the terminal, counted in columns, where a wide letter takes two. Notes wrap, source lines are cut around the part that differs, and from 100 columns on nothing grows wider.

## Motion

The record is written before the report is drawn. Then the box comes first and its bars fill from nothing to their value in 200 ms, fast at first and then settling. Only then is the rest printed, so nothing that has scrolled away is ever drawn again. A box that is taller than the terminal is drawn once, as it ends. The keyboard is not read. Ctrl-C while the bars fill draws the end at once and changes no exit status. Nothing else moves by itself.

## Seeing it

`make look` draws a recorded real run, the progress and the report, without running anything. It is for the owner, since only he can judge it. A machine checks the rest: the exact colours on a terminal, with and without `PH_PANE`, no other colour, the marks, no line too wide, and that a pipe, a file, `--json` and `NO_COLOR` get none of it.
