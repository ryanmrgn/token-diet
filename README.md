# token-diet (v1.0.0)

Zero-dependency skill and CLI toolkit for Claude Code, Antigravity CLI, and Cursor. Reduces token consumption by 2x-3x while limiting context rot from full-file dumps, noisy command logs, and repetitive retry loops.

## How It Cuts Token Usage

1. **Map before reading (`scripts/repo_map.py`)**: Replaces exploratory multi-file reads with a single architectural index containing relative paths, line counts, and top-level symbol locations.
2. **Surgical reads**: Instructs the agent to search with `rg`/`grep` and read `+-30` lines around target symbols instead of dumping entire files >150 lines.
3. **Batched tool turns**: Groups independent reads and searches into parallel calls so conversation history is not re-sent per file.
4. **3-line edit plans**: Requires a short plan (`Files`, `Change`, `Verify`) before non-trivial edits to prevent wasted turns.
5. **Quiet execution (`scripts/run_quiet.py`)**: Compresses passing test, build, and lint runs to a single line and trims failing runs to the relevant tail with ANSI noise removed.
6. **2-attempt loop breaker**: Stops after two failed attempts on the same error and surfaces a 3-line root hypothesis instead of burning tokens on blind retries.
7. **Compact skill footprint**: `SKILL.md` is kept under 50 lines so the skill itself adds minimal baseline context.

## Requirements

- Python 3.10+ (standard library only; no `pip` packages)
- PowerShell 5.1+ (Windows) or Bash (macOS/Linux) for the installer

## Quick Install

### Windows (PowerShell)

```powershell
# Interactive installer
.\install.ps1

# Install globally for all supported agents
.\install.ps1 -Target all -Scope global

# Install into a specific project (dry run first)
.\install.ps1 -Target claude -Scope project -ProjectDir C:\path\to\repo -DryRun
.\install.ps1 -Target claude -Scope project -ProjectDir C:\path\to\repo

# Uninstall
.\install.ps1 -Target all -Scope global -Uninstall
```

Both PowerShell flags (`-Target`, `-Scope`, `-ProjectDir`, `-DryRun`, `-Uninstall`) and GNU flags (`--target`, `--scope`, `--project-dir`, `--dry-run`, `--uninstall`) are accepted.

### macOS / Linux (Bash)

```bash
# Interactive installer
./install.sh

# Install globally for all supported agents
./install.sh --target all --scope global

# Install into a specific project
./install.sh --target cursor --scope project --project-dir /path/to/repo

# Dry run / Uninstall
./install.sh --target antigravity --scope global --dry-run
./install.sh --target all --scope global --uninstall
```

### Install Locations

| Target | Scope | Skill Directory | Slash Commands |
| --- | --- | --- | --- |
| `claude` | `global` | `~/.claude/skills/token-diet/` | `~/.claude/commands/{lean,map,handoff}.md` |
| `claude` | `project` | `<repo>/.claude/skills/token-diet/` | `<repo>/.claude/commands/{lean,map,handoff}.md` |
| `antigravity` | `global` | `~/.gemini/config/skills/token-diet/` | `~/.gemini/config/skills/{lean,map,handoff}/SKILL.md` |
| `antigravity` | `project` | `<repo>/.agents/skills/token-diet/` | `<repo>/.agents/skills/{lean,map,handoff}/SKILL.md` |
| `cursor` | `global` | `~/.cursor/skills/token-diet/` | `~/.cursor/commands/{lean,map,handoff}.md` |
| `cursor` | `project` | `<repo>/.cursor/skills/token-diet/` | `<repo>/.cursor/commands/{lean,map,handoff}.md` |

## Slash Commands

- `/lean [task]` -- Enforces strict `token-diet` rules (repo map, surgical reads, quiet runner, 3-line plan, 2-attempt loop breaker) for the current task.
- `/map [path]` -- Runs `scripts/repo_map.py --stats` on `[path]` (default `.`) and outputs the compact map.
- `/handoff [focus]` -- Produces a <=15-line handoff summary (`Goal`, `Completed`, `Modified Files`, `Open Issue`, `Exact Next Step`) for starting a fresh chat with minimal context.

## CLI Usage

### `scripts/repo_map.py`

Generates a dense symbol map of a repository while skipping `.git`, `node_modules`, `.next`, `dist`, `build`, `__pycache__`, `.venv`, `venv`, `target`, `vendor`, lockfiles, and binary/asset files.

Supports AST extraction for Python (`.py`) and regex extraction for JS/TS/JSX/TSX (`.js`, `.ts`, `.jsx`, `.tsx`), Go (`.go`), and Rust (`.rs`).

```bash
python scripts/repo_map.py [path] [--max-files 120] [--max-symbols 12] [--ext .ts,.tsx,.py] [--stats]
```

Example output:

```text
src/auth/service.py (184L)
L12 class AuthService: login, logout, refresh
L98 def verify_jwt
# stats: 1/1 files | map ~24 tok vs raw ~1480 tok (61.7x smaller, 98.4% saved) | 0.01s
```

### `scripts/run_quiet.py`

Wraps shell commands so successful runs emit one line and failing runs emit a cleaned, bounded tail while preserving the exact exit code.

```bash
python scripts/run_quiet.py [--tail 35] -- pytest -q
python scripts/run_quiet.py --tail 25 -- npm run build
python scripts/run_quiet.py "go test ./..."
```

Output on exit `0`:

```text
OK (exit 0, 214 lines suppressed, 1.4s)
```

Output on non-zero exit:

```text
FAIL (exit 1, showing last 18/214 lines, 1.6s)
...
```

## Packaging

Build a clean release archive at `..\token-diet-v1.0.0.zip` (excluding `__pycache__`, `*.pyc`, `.git`, `.DS_Store`, and `*.zip`):

```powershell
.\pack.ps1
```

## License

MIT. See [LICENSE](LICENSE).
