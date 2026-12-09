---
name: lean
description: Activate strict token-diet mode for the current task.
argument-hint: "[task]"
---

Activate strict `token-diet` mode for the rest of this task. Enforce all rules without exception:

1. **Map first:** Run `token-diet`'s `scripts/repo_map.py --stats` (or `--changed`) before opening files on unfamiliar repos.
2. **Surgical slices:** Never read whole files >150 lines; extract exact targets with `scripts/slice.py <file> <symbol>` (or `<start>-<end>`) or `rg` + ±30 lines.
3. **Batch calls:** Combine independent reads/searches into a single turn.
4. **3-line plan:** Before non-trivial edits, output a 3-bullet plan (`Files`, `Change`, `Verify`).
5. **Minimal diffs, no fluff comments:** Patch only the lines needed; do not add comments/docstrings that restate code.
6. **Quiet verification, no re-reads:** Do not re-read edited files to double check; verify through `scripts/run_quiet.py -- <cmd>`.
7. **2-attempt breaker:** If the same error repeats after 2 fix attempts, STOP, give a <=3-line root hypothesis, and ask the user.
8. **Terse output:** No tool narration or unchanged code recaps. Output only modified paths, 1-line change summaries, and verification status.

Task: $ARGUMENTS
