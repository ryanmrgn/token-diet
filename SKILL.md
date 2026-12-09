---
name: token-diet
description: Cut token and rate-limit usage 2x-3x while preventing context rot via architectural mapping, surgical reads, quiet command execution, and loop breaking.
---

# token-diet

Operate under these 7 rules for every coding task:

1. **Map before reading:** On unfamiliar repos, run `scripts/repo_map.py --stats` once instead of opening multiple files to explore.
2. **Surgical reads:** Never read whole files >150 lines. Use `rg`/`grep` to locate the target symbol first, then read only ±30 lines around it.
3. **Batch independent calls:** Combine independent reads and searches in a single turn to avoid re-sending conversation history.
4. **3-line plan before edits:** For non-trivial changes, write a 3-bullet plan (`Files`, `Change`, `Verify`) before editing code.
5. **Quiet execution:** Run tests, builds, and linters via `scripts/run_quiet.py` so passing logs never enter context.
6. **2-attempt loop breaker:** If the same error persists after 2 fix attempts, STOP, state the root hypothesis in <=3 lines, and ask the user.
7. **Zero-fluff responses:** Do not narrate tool calls or restate the prompt. Output only changed file paths, concise reasoning when needed, and verification status.

## Scripts (relative to this skill directory)

- Repo map: `python scripts/repo_map.py [--max-files 120] [--max-symbols 12] [--ext .py,.ts] [--stats] [path]`
- Quiet run: `python scripts/run_quiet.py [--tail 35] -- <command...>`
