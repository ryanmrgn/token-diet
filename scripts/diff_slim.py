#!/usr/bin/env python3
"""Zero-dependency slim git diff wrapper for token-diet."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _diet_common import (  # noqa: E402
    estimate_tokens,
    find_git_root,
    is_ignored_dir,
    is_ignored_file,
    load_dietignore,
)

DIFF_HEADER_RE = re.compile(r'^diff --git ("?a/.+?"?) ("?b/.+?"?)$')


def _unquote_git_path(token: str) -> str:
    s = token.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1].encode("utf-8").decode("unicode_escape")
    if s.startswith(("a/", "b/")):
        s = s[2:]
    return s


def extract_diff_path(section_lines: list[str]) -> str:
    if section_lines:
        m = DIFF_HEADER_RE.match(section_lines[0])
        if m:
            old_p = _unquote_git_path(m.group(1))
            new_p = _unquote_git_path(m.group(2))
            return new_p or old_p
    for line in section_lines[1:6]:
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            return _unquote_git_path(line[4:])
        if line.startswith("--- ") and not line.startswith("--- /dev/null"):
            return _unquote_git_path(line[4:])
    return "unknown"


def split_diff_sections(raw_diff: str) -> list[list[str]]:
    sections: list[list[str]] = []
    current: list[str] = []
    for line in raw_diff.replace("\r\n", "\n").splitlines():
        if line.startswith("diff --git "):
            if current:
                sections.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        sections.append(current)
    return sections


def is_binary_section(lines: list[str]) -> bool:
    for line in lines[:12]:
        if line.startswith("Binary files ") or line == "GIT binary patch":
            return True
    return False


def run_git_diff(cwd: Path, staged: bool, ref: str | None, context: int) -> tuple[int, str, str]:
    base_cmd = ["git", "-C", str(cwd), "diff", "--no-color", f"-U{context}"]
    if staged:
        cmd = base_cmd + ["--cached"]
        if ref is not None:
            cmd.append(ref)
    else:
        cmd = base_cmd + ([ref] if ref is not None else ["HEAD"])

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")

    # Fallback when repo has no commits yet and default HEAD was requested
    if proc.returncode != 0 and not staged and ref is None and "unknown revision" in stderr.lower():
        proc = subprocess.run(base_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdout = proc.stdout.decode("utf-8", errors="replace")
        stderr = proc.stderr.decode("utf-8", errors="replace")

    return proc.returncode, stdout, stderr


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="diff_slim.py",
        description="Compact git diff skipping lockfiles, binaries, and .dietignore paths.",
    )
    parser.add_argument("path", nargs="?", default=".", help="Repo path (default: .)")
    parser.add_argument("--staged", action="store_true", help="Inspect staged changes (--cached)")
    parser.add_argument(
        "--ref",
        default=None,
        help="Git ref to diff against (default: HEAD when unstaged)",
    )
    parser.add_argument(
        "--context",
        type=int,
        default=1,
        help="Unified diff context lines (default: 1 -> -U1)",
    )
    parser.add_argument(
        "--max-file-lines",
        type=int,
        default=80,
        help="Truncate single-file diffs larger than N lines (default: 80)",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print raw vs slim diff token estimates",
    )

    args = parser.parse_args(argv)
    target = Path(args.path).resolve()
    if not target.exists():
        print(f"Error: path not found: {args.path}", file=sys.stderr)
        return 1

    cwd = target.parent if target.is_file() else target
    git_root = find_git_root(cwd)
    if git_root is None:
        print(f"Error: not a git repository: {args.path}", file=sys.stderr)
        return 1

    rc, raw_diff, stderr = run_git_diff(cwd, args.staged, args.ref, max(0, args.context))
    if rc != 0:
        print(stderr.strip() or f"Error: git diff failed (exit {rc})", file=sys.stderr)
        return rc

    if not raw_diff.strip():
        print("# no diff")
        return 0

    dietignore = load_dietignore(cwd, git_root=git_root)
    sections = split_diff_sections(raw_diff)
    max_lines = max(1, args.max_file_lines)

    out_chunks: list[str] = []
    skipped = 0
    truncated = 0
    kept = 0

    for sec in sections:
        rel_path = extract_diff_path(sec)
        p_obj = Path(rel_path)

        if (
            is_binary_section(sec)
            or any(is_ignored_dir(part) for part in p_obj.parts[:-1])
            or is_ignored_file(p_obj)
            or dietignore.matches_file(rel_path)
        ):
            skipped += 1
            continue

        kept += 1
        # Strip noisy `index hash..hash mode` metadata line
        compact_lines = [line for line in sec if not line.startswith("index ")]

        added = sum(1 for l in compact_lines if l.startswith("+") and not l.startswith("+++ "))
        removed = sum(1 for l in compact_lines if l.startswith("-") and not l.startswith("--- "))

        if len(compact_lines) > max_lines:
            truncated += 1
            out_chunks.append(
                f"{rel_path}: +{added}/-{removed} lines (truncated; use slice.py to inspect)"
            )
        else:
            out_chunks.append("\n".join(compact_lines))

    if skipped > 0:
        out_chunks.append(f"# skipped {skipped} ignored/binary/lock file(s)")

    slim_text = "\n".join(out_chunks)
    if slim_text:
        print(slim_text)
    else:
        print("# no diff (all changes ignored)")

    if args.stats:
        raw_tok = estimate_tokens(len(raw_diff))
        slim_tok = estimate_tokens(len(slim_text))
        if raw_tok > 0 and slim_tok > 0:
            ratio = raw_tok / slim_tok
            saved_pct = max(0.0, (1.0 - (slim_tok / raw_tok)) * 100.0)
            savings = f"{ratio:.1f}x smaller, {saved_pct:.1f}% saved"
        else:
            savings = "100.0% saved" if raw_tok > 0 else "n/a"
        print(
            f"# stats: {kept}/{len(sections)} files ({skipped} skipped, {truncated} truncated) | "
            f"slim ~{slim_tok} tok vs raw ~{raw_tok} tok ({savings})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
