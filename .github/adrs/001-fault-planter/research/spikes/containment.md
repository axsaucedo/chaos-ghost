# Spike: containment

**Question.** Can a check run in a copy be stopped from touching anything outside it?

**Answer.** Yes on this Mac, with `sandbox-exec` and the 12-line profile below. Measured 2026-12-24 on macOS 27.3.1 with a harmless script that tried each action once.

| Action | Result |
|---|---|
| write in the copy, its HOME and its TMPDIR | works |
| write, delete, chmod outside, or write through a link that points outside | refused |
| TCP on IPv4 and IPv6, UDP, DNS | refused |
| TCP on localhost, unix socket inside the copy | works |
| signal a process it did not start | refused |
| signal its own child | works |
| git, cc and a compiled program | work, with a harmless warning about the `xcrun` cache |
| open a pty | refused |

```
(version 1)
(allow default)
(deny network*)
(allow network-outbound (remote ip "localhost:*"))
(allow network-bind network-inbound (local ip "localhost:*"))
(allow network* (local unix-socket (subpath (param "BOX"))) (remote unix-socket (subpath (param "BOX"))))
(deny file-write*)
(allow file-write* (subpath (param "BOX")) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))
(deny signal)
(allow signal (target same-sandbox))
(deny appleevent-send)
```

**The first profile was wrong.** It allowed `network*` with a local address of localhost, and an outgoing connection to 1.1.1.1 went through. Only the script that tried it showed that. So the refusals need a standing check in our own suite, and not only a profile that looks right.

**What it does not cover.** Reading is not limited, but nothing read can leave. Services that listen on localhost can be reached. Projects whose checks need a pty fail on the clean run. Opening ptys would mean writing to `/dev/ttys*`, which are also the owner's terminals, so that stays refused. Apple events are denied in the profile, but that rule was not tried. It guards against accidents, not against hostile code. `sandbox-exec` exists on macOS only, and Apple calls it deprecated.
