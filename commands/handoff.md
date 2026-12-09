---
name: handoff
description: Generate a <=15-line handoff brief to continue work in a fresh chat.
argument-hint: "[focus]"
---

Summarize the current session into a copy-ready handoff brief strictly `<= 15` lines total (including headings). Omit narration, history, and tool output. Use this exact structure:

- **Goal:** <1 line>
- **Completed:** <comma-separated facts or <=3 terse bullets>
- **Modified Files:** <file paths only, or "None">
- **Open Issue:** <current blocker/failing test with exact error, or "None">
- **Exact Next Step:** <single concrete action/command to run first in the new chat>

Optional focus: $ARGUMENTS
