#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_FILES=(
  "SKILL.md"
  "scripts/_diet_common.py"
  "scripts/repo_map.py"
  "scripts/slice.py"
  "scripts/deps.py"
  "scripts/run_quiet.py"
  "scripts/diff_slim.py"
  "scripts/grep_slim.py"
  "scripts/budget.py"
  "scripts/handoff.py"
)
COMMAND_NAMES=("lean" "map" "handoff")

TARGET=""
SCOPE=""
PROJECT_DIR=""
DRY_RUN=0
UNINSTALL=0
INTERACTIVE=0

lower() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]'
}

usage() {
  cat <<'EOF'
Usage:
  ./install.sh                        Interactive mode
  ./install.sh [options]              Non-interactive mode

Options:
  --target <val>                      claude | antigravity | cursor | all (default: all)
  --scope <val>                       global | project (default: global)
  --project-dir <path>                Project root when scope=project (default: .)
  --dry-run                           Print actions without modifying files
  --uninstall                         Remove installed skill and commands
  -h, --help                          Show this help
EOF
}

if [[ $# -eq 0 ]]; then
  INTERACTIVE=1
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --target)
      [[ $# -ge 2 ]] || { echo "Error: --target requires a value" >&2; exit 2; }
      TARGET="$(lower "$2")"
      shift 2
      ;;
    --target=*)
      TARGET="$(lower "${1#*=}")"
      shift
      ;;
    --scope)
      [[ $# -ge 2 ]] || { echo "Error: --scope requires a value" >&2; exit 2; }
      SCOPE="$(lower "$2")"
      shift 2
      ;;
    --scope=*)
      SCOPE="$(lower "${1#*=}")"
      shift
      ;;
    --project-dir)
      [[ $# -ge 2 ]] || { echo "Error: --project-dir requires a value" >&2; exit 2; }
      PROJECT_DIR="$2"
      shift 2
      ;;
    --project-dir=*)
      PROJECT_DIR="${1#*=}"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    *)
      echo "Error: unknown argument: $1 (use --help for usage)" >&2
      exit 2
      ;;
  esac
done

if [[ $INTERACTIVE -eq 1 ]]; then
  echo "token-diet v1.3.0 installer"
  echo "Select target: [1] claude  [2] antigravity  [3] cursor  [4] all (default: 4)"
  read -r -p "Target: " t_choice
  case "$(lower "$t_choice")" in
    1|claude) TARGET="claude" ;;
    2|antigravity) TARGET="antigravity" ;;
    3|cursor) TARGET="cursor" ;;
    ""|4|all) TARGET="all" ;;
    *) echo "Invalid target: $t_choice" >&2; exit 1 ;;
  esac

  echo "Select scope: [1] global  [2] project (default: 1)"
  read -r -p "Scope: " s_choice
  case "$(lower "$s_choice")" in
    ""|1|global) SCOPE="global" ;;
    2|project) SCOPE="project" ;;
    *) echo "Invalid scope: $s_choice" >&2; exit 1 ;;
  esac

  if [[ "$SCOPE" == "project" ]]; then
    read -r -p "Project directory (default: .): " p_choice
    PROJECT_DIR="${p_choice:-.}"
  fi

  echo "Action: [1] install  [2] uninstall (default: 1)"
  read -r -p "Action: " a_choice
  case "$(lower "$a_choice")" in
    ""|1|install) UNINSTALL=0 ;;
    2|uninstall) UNINSTALL=1 ;;
    *) echo "Invalid action: $a_choice" >&2; exit 1 ;;
  esac
fi

TARGET="${TARGET:-all}"
SCOPE="${SCOPE:-global}"
PROJECT_DIR="${PROJECT_DIR:-.}"

case "$TARGET" in
  claude|antigravity|cursor|all) ;;
  *) echo "Error: invalid target '$TARGET' (expected claude|antigravity|cursor|all)" >&2; exit 2 ;;
esac

case "$SCOPE" in
  global|project) ;;
  *) echo "Error: invalid scope '$SCOPE' (expected global|project)" >&2; exit 2 ;;
esac

if [[ "$SCOPE" == "project" ]]; then
  if [[ -d "$PROJECT_DIR" ]]; then
    PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"
  elif [[ $DRY_RUN -eq 0 ]]; then
    echo "Error: project directory does not exist: $PROJECT_DIR" >&2
    exit 1
  fi
fi

if [[ "$TARGET" == "all" ]]; then
  TARGETS=("claude" "antigravity" "cursor")
else
  TARGETS=("$TARGET")
fi

copy_safe() {
  local src="$1"
  local dst="$2"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[DRY-RUN] COPY $src -> $dst"
    return
  fi
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
  if [[ "$dst" == *.py ]]; then
    chmod +x "$dst"
  fi
  echo "[INSTALL] $dst"
}

remove_safe() {
  local target_path="$1"
  if [[ ! -e "$target_path" ]]; then
    echo "[SKIP] Not present: $target_path"
    return
  fi
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[DRY-RUN] REMOVE $target_path"
    return
  fi
  rm -rf "$target_path"
  echo "[REMOVE] $target_path"
}

for agent in "${TARGETS[@]}"; do
  if [[ "$SCOPE" == "global" ]]; then
    case "$agent" in
      claude)      base="$HOME/.claude" ;;
      antigravity) base="$HOME/.gemini/config" ;;
      cursor)      base="$HOME/.cursor" ;;
    esac
  else
    case "$agent" in
      claude)      base="$PROJECT_DIR/.claude" ;;
      antigravity) base="$PROJECT_DIR/.agents" ;;
      cursor)      base="$PROJECT_DIR/.cursor" ;;
    esac
  fi

  skill_dir="$base/skills/token-diet"
  skills_root="$base/skills"
  commands_dir="$base/commands"

  echo "==> $agent ($SCOPE)"
  if [[ $UNINSTALL -eq 1 ]]; then
    remove_safe "$skill_dir"
    for cmd in "${COMMAND_NAMES[@]}"; do
      if [[ "$agent" == "antigravity" ]]; then
        remove_safe "$skills_root/$cmd"
      else
        remove_safe "$commands_dir/$cmd.md"
      fi
    done
  else
    for rel in "${SKILL_FILES[@]}"; do
      copy_safe "$SCRIPT_DIR/$rel" "$skill_dir/$rel"
    done
    for cmd in "${COMMAND_NAMES[@]}"; do
      src="$SCRIPT_DIR/commands/$cmd.md"
      if [[ "$agent" == "antigravity" ]]; then
        copy_safe "$src" "$skills_root/$cmd/SKILL.md"
      else
        copy_safe "$src" "$commands_dir/$cmd.md"
      fi
    done
  fi
done

if [[ $DRY_RUN -eq 1 ]]; then
  echo "Dry run complete. No files were modified."
elif [[ $UNINSTALL -eq 1 ]]; then
  echo "Uninstall complete."
else
  echo "Install complete."
fi
