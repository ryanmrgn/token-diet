---
name: map
description: Run repo_map.py --stats on a target path and print the compact map.
argument-hint: "[path]"
---

Run `token-diet`'s `scripts/repo_map.py --stats` against `$ARGUMENTS` (default to `.` if empty):

```
python "<token-diet-skill-dir>/scripts/repo_map.py" --stats <path>
```

Print the resulting map and stats verbatim. Do not open additional files or add commentary unless the command fails.
