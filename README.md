# token-diet (v1.1.0)

Zero-dependency skill and CLI toolkit for Claude Code, Antigravity CLI, and Cursor. Reduces input and output token consumption by 2x-3x while limiting context rot from full-file dumps, noisy command logs, and repetitive retry loops.

## How It Cuts Token Usage

1. **Map before reading (`scripts/repo_map.py`)**: Replaces exploratory multi-file reads with a single architectural index containing relative paths, line counts, and top-level symbol locations (or `--changed` for active git diffs).
2. **Surgical symbol slicing (`scripts/slice.py`)**: Extracts one exact function, class, method, interface, component, or line range instead of loading whole files >150 lines.
3. **Batched tool turns**: Groups independent reads and searches into parallel calls so conversation history is not re-sent per file.
4. **3-line edit plans & minimal diffs**: Requires a short plan (`Files`, `Change`, `Verify`) before non-trivial edits and patches only changed lines instead of rewriting whole files.
5. **Quiet execution, no post-edit re-reads (`scripts/run_quiet.py`)**: Compresses passing test, build, and lint runs to one line, trims failing runs to the relevant tail with ANSI noise removed, and avoids re-reading edited files just to double check.
6. **2-attempt loop breaker**: Stops after two failed attempts on the same error and surfaces a 3-line root hypothesis instead of burning tokens on blind retries.
7. **Terse output & compact skill footprint**: Skips redundant comments, tool narration, and unchanged code recaps; `SKILL.md` stays under 50 lines.

## Real-World Benchmark

Measured on a 61-file full-stack FastAPI + Next.js application:

| Metric | Raw Codebase | `repo_map.py --stats` | Reduction |
| --- | --- | --- | --- |
| Estimated tokens | ~162,125 tokens | ~2,214 tokens | **73.2x smaller (98.6% saved)** |
| Runtime | -- | 0.31s | Zero dependencies |

## Requirements

- Python 3.10+ (standard library only; no `pip` packages)
- PowerShell 5.1+ (Windows) or Bash 3.2+ (macOS/Linux) for the installer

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

- `/lean [task]` -- Enforces strict `token-diet` rules (`repo_map.py`, `slice.py`, `run_quiet.py`, 3-line plan, minimal diffs, 2-attempt loop breaker) for the current task.
- `/map [path]` -- Runs `scripts/repo_map.py --stats` on `[path]` (default `.`) and outputs the compact map.
- `/handoff [focus]` -- Produces a <=15-line handoff summary (`Goal`, `Completed`, `Modified Files`, `Open Issue`, `Exact Next Step`) for starting a fresh chat with minimal context.

## CLI Usage

### `scripts/repo_map.py`

Generates a dense symbol map of a repository while skipping `.git`, `node_modules`, `.next`, `dist`, `build`, `__pycache__`, `.venv`, `venv`, `target`, `vendor`, lockfiles, binary/asset files, and secret env files (`.env`, `.env.local`, `.env.production`, `.env.development`, `.env.*`, while preserving `.env.example` and `.env.template`).

Supports AST extraction for Python (`.py`) and regex extraction for JS/TS/JSX/TSX (`.js`, `.ts`, `.jsx`, `.tsx`), Go (`.go`), and Rust (`.rs`).

```bash
python scripts/repo_map.py [path] [--changed] [--max-files 120] [--max-symbols 12] [--ext .ts,.tsx,.py] [--stats]
```

Use `--changed` to map only git-modified and untracked files (prints `# no changed files` and exits `0` when working tree is clean):

```bash
python scripts/repo_map.py --changed --stats
```

Example output:

```text
src/auth/service.py (184L)
L12 class AuthService: login, logout, refresh
L98 def verify_jwt
# stats: 1/1 files | map ~24 tok vs raw ~1480 tok (61.7x smaller, 98.4% saved) | 0.01s
```

### `scripts/slice.py`

Extracts a single symbol definition or exact line range with `L<n>:` prefixes. Uses stdlib `ast` for Python (including decorators and `Class.method` lookup) and balanced-brace tracking for JS/TS/JSX/TSX, Go, and Rust. On a missing symbol, prints up to 10 top-level symbols in that file and exits `1`.

```bash
python scripts/slice.py src/auth/service.py AuthService
python scripts/slice.py src/auth/service.py AuthService.login
python scripts/slice.py web/App.tsx App
python scripts/slice.py src/auth/service.py 40-85
```

Example output:

```text
L26: def verify_jwt(token: str) -> bool:
L27:     return len(token) > 10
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

Build a clean release archive at `..\token-diet-v1.1.0.zip` (excluding `__pycache__`, `*.pyc`, `.git`, `.DS_Store`, and `*.zip`):

```powershell
.\pack.ps1
```

## License

MIT. See [LICENSE](LICENSE).
