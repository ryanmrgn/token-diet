#!/usr/bin/env python3
"""Zero-dependency noise-free regex search for token-diet."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _diet_common import (  # noqa: E402
    iter_repo_files,
    load_dietignore,
    parse_exts,
    read_text_file,
)

MAX_LINE_CHARS = 120


def trim_line(line: str) -> str:
    s = line.strip()
    if len(s) > MAX_LINE_CHARS:
        return s[: MAX_LINE_CHARS - 3] + "..."
    return s


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="grep_slim.py",
        description="Noise-free pure-Python regex search respecting auto-ignores and .dietignore.",
    )
    parser.add_argument("pattern", help="Regular expression pattern to search for")
    parser.add_argument("path", nargs="?", default=".", help="Target path (default: .)")
    parser.add_argument(
        "--max-per-file",
        type=int,
        default=5,
        help="Max matches printed per file (default: 5)",
    )
    parser.add_argument(
        "--max-total",
        type=int,
        default=40,
        help="Max total match lines printed (default: 40)",
    )
    parser.add_argument(
        "-i",
        "--ignore-case",
        action="store_true",
        help="Case-insensitive regex search",
    )
    parser.add_argument(
        "--ext",
        default=None,
        help="Comma-separated extensions filter, e.g. .py,.ts",
    )

    args = parser.parse_args(argv)
    target = Path(args.path).resolve()
    if not target.exists():
        print(f"Error: path not found: {args.path}", file=sys.stderr)
        return 1

    flags = re.IGNORECASE if args.ignore_case else 0
    try:
        regex = re.compile(args.pattern, flags)
    except re.error as exc:
        print(f"Error: invalid regex: {exc}", file=sys.stderr)
        return 2

    max_per_file = max(1, args.max_per_file)
    max_total = max(1, args.max_total)
    ext_filter = parse_exts(args.ext)
    dietignore = load_dietignore(target)
    files = iter_repo_files(target, ext_filter, dietignore)
    base_dir = target.parent if target.is_file() else target

    out_lines: list[str] = []
    emitted = 0
    hit_total_cap = False

    for fpath in files:
        res = read_text_file(fpath)
        if res is None:
            continue
        text, _ = res
        rel = fpath.relative_to(base_dir).as_posix()

        file_matches: list[tuple[int, str]] = []
        for lineno, line in enumerate(text.splitlines(), 1):
            if regex.search(line):
                file_matches.append((lineno, line))

        if not file_matches:
            continue

        if emitted >= max_total:
            hit_total_cap = True
            break

        remaining = max_total - emitted
        show_count = min(len(file_matches), max_per_file, remaining)
        for lineno, line in file_matches[:show_count]:
            out_lines.append(f"{rel}:{lineno}: {trim_line(line)}")
        emitted += show_count

        extra = len(file_matches) - show_count
        if extra > 0:
            if show_count == max_per_file:
                out_lines.append(f"  ... +{extra} more matches in {rel}")
            else:
                hit_total_cap = True
                break

    if not out_lines:
        print("# no matches")
        return 0

    print("\n".join(out_lines))
    if hit_total_cap:
        print(f"# ... truncated at --max-total {max_total} (narrow path, pattern, or --ext)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
