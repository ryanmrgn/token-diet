# token-diet (v1.3.0)

Zero-dependency skill and CLI toolkit for Claude Code, Antigravity CLI, and Cursor. Reduces input and output token consumption by 2x-3x while limiting context rot from full-file dumps, noisy diffs, unbounded grep output, cascade error spam, and repetitive retry loops.

![token-diet benchmark](assets/benchmark-preview.svg)

## How It Cuts Token Usage

1. **Map before reading (`scripts/repo_map.py`)**: Replaces exploratory multi-file reads with a single architectural index containing relative paths, line counts, and top-level symbol locations (or `--changed` for active git diffs).
2. **Noise-free search & surgical slices (`scripts/grep_slim.py`, `scripts/slice.py`)**: Caps regex matches per file and total, then extracts one exact function, class, method, interface, component, or line range instead of dumping whole files >150 lines.
3. **Blast-radius checks (`scripts/deps.py`)**: Shows what a target file imports and every local file that imports it before editing shared modules or types.
4. **Slim diffs (`scripts/diff_slim.py`)**: Strips lockfiles, binaries, minified assets, and `.dietignore` paths from git diffs while truncating oversized single-file diffs to a 1-line summary.
5. **Quiet dedup execution (`scripts/run_quiet.py`)**: Compresses passing runs to one line; on failure, deduplicates cascade errors (`(xN similar)`) and preserves both the root error head (`--head 15`) and final summary tail (`--tail 20`).
6. **Token budgeting & deterministic handoffs (`scripts/budget.py`, `scripts/handoff.py`)**: Estimates tokens before loading heavy files and offloads git state collection for `/handoff` from the LLM to Python.
7. **Compact skill footprint**: `SKILL.md` stays strictly under 50 lines.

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

- `/lean [task]` -- Enforces strict `token-diet` rules (`repo_map.py`, `grep_slim.py`, `slice.py`, `deps.py`, `diff_slim.py`, `run_quiet.py`, 3-line plan, minimal diffs, 2-attempt loop breaker) for the current task.
- `/map [path]` -- Runs `scripts/repo_map.py --stats` on `[path]` (default `.`) and outputs the compact map.
- `/handoff [focus]` -- Runs `scripts/handoff.py` for deterministic git state, then appends only `Goal`, `Open Issue`, and `Exact Next Step` for starting a fresh chat.

## `.dietignore`

Drop a `.dietignore` file in your repository root (or target directory) using gitignore-style glob patterns (`#` comments and blank lines ignored). It is automatically applied by `repo_map.py`, `deps.py`, `diff_slim.py`, `grep_slim.py`, and `budget.py`.

See [.dietignore.example](.dietignore.example):

```gitignore
migrations/
fixtures/
*.generated.*
*.min.*
```

All scripts also auto-ignore `.git`, `node_modules`, `.next`, `dist`, `build`, `__pycache__`, `.venv`, `venv`, `target`, `vendor`, lockfiles, binary/asset files, and secret env files (`.env`, `.env.local`, `.env.production`, `.env.development`, `.env.*`, while preserving `.env.example` and `.env.template`).

## CLI Usage

### 1. `scripts/repo_map.py`

Generates a dense symbol map of a repository (Python AST; JS/TS/JSX/TSX, Go, and Rust regex).

```bash
python scripts/repo_map.py [path] [--changed] [--max-files 120] [--max-symbols 12] [--ext .ts,.tsx,.py] [--stats]
```

Use `--changed` to map only git-modified and untracked files (prints `# no changed files` and exits `0` when clean).

### 2. `scripts/slice.py`

Extracts a single symbol definition or exact line range with `L<n>:` prefixes. Uses stdlib `ast` for Python (including decorators and `Class.method`) and balanced-brace tracking for JS/TS/JSX/TSX, Go, and Rust.

```bash
python scripts/slice.py src/auth/service.py AuthService
python scripts/slice.py src/auth/service.py AuthService.login
python scripts/slice.py web/App.tsx App
python scripts/slice.py src/auth/service.py 40-85
```

### 3. `scripts/deps.py`

Analyzes blast radius for a target file: lists local files it imports (`imports`) and local files that import it (`imported_by`). Supports Python (`ast` relative and local imports) and JS/TS/JSX/TSX (`import`/`export from`/`require`/`import()`, relative paths and `@/` -> `src/` aliases).

```bash
python scripts/deps.py backend/app/pricing.py [repo_root]
```

Example output:

```text
target: backend/app/pricing.py
imports (2):
backend/app/forwarders.py
backend/app/models.py
imported_by (2):
backend/app/routers/lists.py
backend/app/routers/products.py
```

### 4. `scripts/diff_slim.py`

Produces a compact unified diff (`-U1` default), skipping lockfiles, binaries, minified assets, and `.dietignore` matches. Any single file exceeding `--max-file-lines` collapses to `<file>: +X/-Y lines (truncated; use slice.py to inspect)`.

```bash
python scripts/diff_slim.py [path] [--staged] [--ref HEAD] [--context 1] [--max-file-lines 80] [--stats]
```

### 5. `scripts/grep_slim.py`

Pure-Python regex search (no external `rg` required) with per-file and total caps, 120-char line trimming, auto-ignores, and `.dietignore` filtering.

```bash
python scripts/grep_slim.py <pattern> [path] [--max-per-file 5] [--max-total 40] [--ignore-case] [--ext .py,.ts]
```

### 6. `scripts/budget.py`

Estimates token counts (~4 chars/token) for a single file (flags `> 2000 tok` with `heavy — use slice.py`), a directory (total + top `--top` heaviest files), or piped stdin (`-`).

```bash
python scripts/budget.py src/auth/service.py
python scripts/budget.py . --top 10
python scripts/repo_map.py . | python scripts/budget.py -
```

### 7. `scripts/run_quiet.py`

Wraps shell commands so passing runs emit one line (`OK (exit 0, <N> lines suppressed, <X.X>s)`). On non-zero exit, strips ANSI codes and blank lines, collapses repeated/cascade error lines into `<line> (x<N> similar)`, and preserves both the root error head (`--head 15`) and final summary tail (`--tail 20`) while returning the exact exit code.

```bash
python scripts/run_quiet.py [--head 15] [--tail 20] -- pytest -q
python scripts/run_quiet.py "go test ./..."
```

### 8. `scripts/handoff.py`

Prints a <=12-line deterministic git state block (branch, dirty count, compact diffstat, last 3 commits, and up to 15 `git status --short` entries) for `/handoff`.

```bash
python scripts/handoff.py [repo_root]
```

## Packaging

Build a clean release archive at `..\token-diet-v1.3.0.zip` (excluding `__pycache__`, `*.pyc`, `.git`, `.DS_Store`, and `*.zip`):

```powershell
.\pack.ps1
```

## License

MIT. See [LICENSE](LICENSE).
