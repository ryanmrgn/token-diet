#!/usr/bin/env python3
"""Zero-dependency deterministic git state collector for /handoff."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _diet_common import find_git_root  # noqa: E402

MAX_STATUS_FILES = 15
ITEMS_PER_LINE = 3
MAX_SUBJECT_CHARS = 72


def run_git(cwd: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace").strip()


def get_branch(cwd: Path) -> str:
    rc, out = run_git(cwd, "symbolic-ref", "--short", "HEAD")
    if rc == 0 and out:
        return out
    rc, out = run_git(cwd, "rev-parse", "--short", "HEAD")
    if rc == 0 and out:
        return f"detached@{out}"
    return "(unborn)"


def get_recent_commits(cwd: Path, limit: int = 3) -> list[str]:
    rc, out = run_git(cwd, "log", f"-n{limit}", "--format=%h %s")
    if rc != 0 or not out:
        return []
    commits: list[str] = []
    for line in out.splitlines():
        if len(line) > MAX_SUBJECT_CHARS:
            line = line[: MAX_SUBJECT_CHARS - 3] + "..."
        commits.append(line)
    return commits


def get_status_entries(cwd: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(cwd), "status", "--short", "-uall"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        return []
    out = proc.stdout.decode("utf-8", errors="replace")
    return [line.rstrip() for line in out.splitlines() if line.strip()]


def get_compact_diffstat(cwd: Path) -> str:
    # Prefer combined staged + unstaged vs HEAD; fall back to cached for unborn HEAD
    rc, out = run_git(cwd, "diff", "--stat", "HEAD")
    if rc != 0:
        rc, out = run_git(cwd, "diff", "--cached", "--stat")
    if rc != 0 or not out:
        return "clean"
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else "clean"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="handoff.py",
        description="Print a <=12-line deterministic git state block for session handoffs.",
    )
    parser.add_argument(
        "repo_root", nargs="?", default=".", help="Repository path (default: .)"
    )
    args = parser.parse_args(argv)

    target = Path(args.repo_root).resolve()
    if not target.exists():
        print(f"Error: path not found: {args.repo_root}", file=sys.stderr)
        return 1

    git_root = find_git_root(target)
    if git_root is None:
        print(f"Error: not a git repository: {args.repo_root}", file=sys.stderr)
        return 1

    branch = get_branch(git_root)
    status_entries = get_status_entries(git_root)
    commits = get_recent_commits(git_root, limit=3)
    diffstat = get_compact_diffstat(git_root)

    lines: list[str] = [
        f"Branch: {branch} | Dirty: {len(status_entries)} file(s)",
        f"Diffstat: {diffstat}",
    ]

    if commits:
        lines.append("Commits:")
        for c in commits:
            lines.append(f"  {c}")
    else:
        lines.append("Commits: (none)")

    if status_entries:
        shown = [e.strip() for e in status_entries[:MAX_STATUS_FILES]]
        extra = len(status_entries) - len(shown)
        header = f"Changed ({len(status_entries)}):"
        if extra > 0:
            header = f"Changed ({len(status_entries)}, +{extra} more):"
        lines.append(header)
        for idx in range(0, len(shown), ITEMS_PER_LINE):
            chunk = shown[idx : idx + ITEMS_PER_LINE]
            lines.append("  " + ", ".join(chunk))
    else:
        lines.append("Changed: (clean)")

    print("\n".join(lines[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
