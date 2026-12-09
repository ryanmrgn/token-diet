---
name: lean
description: Activate strict token-diet mode for the current task.
argument-hint: "[task]"
---

Activate strict `token-diet` mode for the rest of this task. Enforce all rules without exception:

1. **Map first:** Run `token-diet`'s `scripts/repo_map.py --stats` (or `--changed`) before opening files on unfamiliar repos.
2. **Slim search & surgical slices:** Search with `scripts/grep_slim.py` and extract exact symbols with `scripts/slice.py <file> <symbol>` (never dump whole files >150L).
3. **Check blast radius:** Run `scripts/deps.py <file>` before editing shared modules or types.
4. **Batch calls:** Combine independent reads/searches into a single turn.
5. **3-line plan:** Before non-trivial edits, output a 3-bullet plan (`Files`, `Change`, `Verify`).
6. **Minimal diffs & slim reviews:** Patch only the lines needed, skip redundant comments, and review changes with `scripts/diff_slim.py --stats`.
7. **Quiet verification, no re-reads:** Do not re-read edited files to double check; verify through `scripts/run_quiet.py -- <cmd>`.
8. **2-attempt breaker:** If the same error repeats after 2 fix attempts, STOP, give a <=3-line root hypothesis, and ask the user.
9. **Terse output:** No tool narration or unchanged code recaps. Output only modified paths, 1-line change summaries, and verification status.

Task: $ARGUMENTS
