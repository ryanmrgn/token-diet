#!/usr/bin/env python3
"""Zero-dependency token budget estimator for files, directories, and stdin."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _diet_common import (  # noqa: E402
    estimate_tokens,
    iter_repo_files,
    load_dietignore,
    read_text_file,
)

HEAVY_TOKEN_THRESHOLD = 2000


def count_lines(text: str) -> int:
    return text.count("\n") + (1 if text and not text.endswith("\n") else 0)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="budget.py",
        description="Estimate token count (~4 chars/token) for a file, directory, or stdin (-).",
    )
    parser.add_argument("path", help="File path, directory path, or '-' for stdin")
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of heaviest files to display for directories (default: 10)",
    )

    args = parser.parse_args(argv)

    if args.path == "-":
        raw = sys.stdin.buffer.read()
        text = raw.decode("utf-8-sig", errors="replace")
        lines = count_lines(text)
        toks = estimate_tokens(len(text))
        hint = " (heavy — consider trimming)" if toks > HEAVY_TOKEN_THRESHOLD else ""
        print(f"stdin: {lines}L | ~{toks} tok{hint}")
        return 0

    target = Path(args.path).resolve()
    if not target.exists():
        print(f"Error: path not found: {args.path}", file=sys.stderr)
        return 1

    if target.is_file():
        res = read_text_file(target)
        if res is None:
            print(f"Error: binary or unreadable file: {args.path}", file=sys.stderr)
            return 1
        text, _ = res
        lines = count_lines(text)
        toks = estimate_tokens(len(text))
        hint = " | heavy — use slice.py" if toks > HEAVY_TOKEN_THRESHOLD else ""
        print(f"{args.path}: {lines}L | ~{toks} tok{hint}")
        return 0

    dietignore = load_dietignore(target)
    files = iter_repo_files(target, None, dietignore)

    entries: list[tuple[int, int, str]] = []
    total_lines = 0
    total_toks = 0

    for fpath in files:
        res = read_text_file(fpath)
        if res is None:
            continue
        text, _ = res
        lines = count_lines(text)
        toks = estimate_tokens(len(text))
        rel = fpath.relative_to(target).as_posix()
        entries.append((toks, lines, rel))
        total_lines += lines
        total_toks += toks

    entries.sort(key=lambda item: (-item[0], item[2]))
    print(f"{args.path}: {len(entries)} files | {total_lines}L | ~{total_toks} tok")

    top_n = max(0, args.top)
    if entries and top_n > 0:
        print(f"Top {min(top_n, len(entries))} heaviest:")
        for toks, lines, rel in entries[:top_n]:
            flag = " [heavy — use slice.py]" if toks > HEAVY_TOKEN_THRESHOLD else ""
            print(f"  ~{toks} tok ({lines}L)  {rel}{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
