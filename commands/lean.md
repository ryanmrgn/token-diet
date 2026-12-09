---
name: lean
description: Activate strict token-diet mode for the current task.
argument-hint: "[task]"
---

Activate strict `token-diet` mode for the rest of this task. Enforce all rules without exception:

1. **Map first:** If the repo layout is unknown, run `token-diet`'s `scripts/repo_map.py --stats` once before reading files.
2. **Surgical reads:** Never read whole files >150 lines; locate symbols with `rg`/`grep` and read ±30 lines around matches.
3. **Batch calls:** Combine independent reads/searches into a single turn.
4. **3-line plan:** Before editing non-trivial code, output a 3-bullet plan (`Files`, `Change`, `Verify`).
5. **Quiet execution:** Wrap all test, build, and lint commands with `token-diet`'s `scripts/run_quiet.py -- <cmd>`.
6. **2-attempt breaker:** If the same error repeats after 2 fix attempts, STOP, give a <=3-line root hypothesis, and ask the user.
7. **Zero fluff:** No tool narration or prompt restatement. Report only modified paths, terse reasoning if needed, and verification status.

Task: $ARGUMENTS
