---
name: token-diet
description: Cut input and output token usage 2x-3x while preventing context rot via repo mapping, blast-radius deps, slim search/diff, surgical slicing, quiet dedup execution, and automated handoffs.
---

# token-diet

Follow these rules on every coding task:

1. **Map before reading:** Run `scripts/repo_map.py --stats` once on unfamiliar repos (or `--changed` for active diffs) instead of opening multiple files.
2. **Slim search & surgical slices:** Locate targets with `scripts/grep_slim.py` and read only the needed symbol via `scripts/slice.py <file> <symbol>` (never dump whole files >150L).
3. **Check blast radius:** Run `scripts/deps.py <file>` before editing shared modules or types to see upstream imports and reverse dependents.
4. **Batch independent calls:** Combine parallel reads and searches into a single turn to avoid re-sending conversation history.
5. **3-line plan & minimal diffs:** State a 3-bullet plan (`Files`, `Change`, `Verify`) before non-trivial edits; patch only changed lines and review via `scripts/diff_slim.py --stats`.
6. **No redundant comments:** Skip comments or docstrings that merely restate the code or symbol name.
7. **Quiet execution, no re-reads:** Do not re-read files after editing to double check — verify via `scripts/run_quiet.py -- <cmd>`.
8. **2-attempt loop breaker:** If the same error persists after 2 fix attempts, STOP, state the root hypothesis in <=3 lines, and ask the user.
9. **Terse output:** Skip tool narration, prompt restatement, and unchanged code recaps. Report only modified paths, a 1-line summary of each change, and verification status.

## Scripts (relative to this skill directory)

- Map: `python scripts/repo_map.py [--changed] [--ext .py,.ts] [--stats] [path]`
- Deps: `python scripts/deps.py <target_file> [repo_root]`
- Search: `python scripts/grep_slim.py <pattern> [path] [--max-per-file 5] [--max-total 40]`
- Slice: `python scripts/slice.py <file> <symbol_name | start-end>`
- Diff: `python scripts/diff_slim.py [--staged] [--context 1] [--max-file-lines 80] [--stats]`
- Quiet run: `python scripts/run_quiet.py [--head 15] [--tail 20] -- <command...>`
- Budget: `python scripts/budget.py <path | -> [--top 10]`
- Handoff: `python scripts/handoff.py [repo_root]`
