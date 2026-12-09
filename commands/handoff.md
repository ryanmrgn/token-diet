---
name: handoff
description: Generate a compact handoff brief using scripts/handoff.py plus 3 agent summary lines.
argument-hint: "[focus]"
---

1. Run `token-diet`'s `scripts/handoff.py` on the current repository and print its output verbatim:

```
python "<token-diet-skill-dir>/scripts/handoff.py" .
```

2. Immediately below that output, append ONLY these 3 ultra-short lines (no narration, no extra sections):

- **Goal:** <1 line>
- **Open Issue:** <exact blocker/failing error, or None>
- **Exact Next Step:** <single concrete action/command to run first in the new chat>

Optional focus: $ARGUMENTS
