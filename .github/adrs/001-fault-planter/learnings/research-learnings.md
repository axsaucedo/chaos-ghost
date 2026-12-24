# Learnings: research

- 2026-12-24. A sandbox profile that reads right can still leak. The first one let TCP out to the internet, because a rule on the local address also matched outgoing connections. Only trying the action showed it.
