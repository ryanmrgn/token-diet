---
name: token-diet
description: Cut input and output token usage 2x-3x while preventing context rot via repo mapping, surgical symbol slicing, quiet execution, minimal diffs, and loop breaking.
---

# token-diet

Follow these rules on every coding task:

1. **Map before reading:** On unfamiliar repos, run `scripts/repo_map.py --stats` once (or `--changed` for active diffs) instead of opening multiple files.
2. **Surgical slices:** Never read whole files >150 lines. Use `scripts/slice.py <file> <symbol>` (or `<start>-<end>`) or `rg` + ±30 lines to read only the target symbol.
3. **Batch independent calls:** Combine parallel reads and searches into a single turn to avoid re-sending conversation history.
4. **3-line plan before edits:** For non-trivial changes, state a 3-bullet plan (`Files`, `Change`, `Verify`) before touching code.
5. **Minimal-diff edits:** Never rewrite whole files when a targeted patch works.
6. **No redundant comments:** Skip comments or docstrings that merely restate the code or symbol name.
7. **Quiet execution, no re-reads:** Do not re-read files after editing to double check — verify via `scripts/run_quiet.py -- <cmd>`.
8. **2-attempt loop breaker:** If the same error persists after 2 fix attempts, STOP, state the root hypothesis in <=3 lines, and ask the user.
9. **Terse output:** Skip tool narration, prompt restatement, and unchanged code recaps. Report only modified paths, a 1-line summary of each change, and verification status.

## Scripts (relative to this skill directory)

- Map: `python scripts/repo_map.py [--changed] [--max-files 120] [--max-symbols 12] [--ext .py,.ts] [--stats] [path]`
- Slice: `python scripts/slice.py <file> <symbol_name | start-end>`
- Quiet run: `python scripts/run_quiet.py [--tail 35] -- <command...>`
