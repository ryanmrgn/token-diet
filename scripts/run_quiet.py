#!/usr/bin/env python3
"""Zero-dependency quiet command runner for token-diet."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time

ANSI_RE = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|\x1b[@-Z\\-_]"
)

# High-signal error/failure section anchors across common test runners & compilers
FAILURE_SECTION_PATTERNS = [
    re.compile(r"^=+\s*(FAILURES|ERRORS|short test summary info)\s*=+", re.IGNORECASE),
    re.compile(r"^Traceback \(most recent call last\):"),
    re.compile(r"^Summary of all failing tests", re.IGNORECASE),
    re.compile(r"^FAIL\s+\S+"),
    re.compile(r"^--- FAIL:\s+"),
    re.compile(r"^failures:\s*$"),
    re.compile(r"^error(\[E\d+\])?:"),
    re.compile(r"\berror TS\d+:"),
    re.compile(r"^\s*●\s+"),
    re.compile(r"^(ERROR|FAILED|FATAL)\b"),
]

USAGE = """Usage:
  python run_quiet.py [--tail 35] -- <command...>
  python run_quiet.py [--tail 35] "<shell command>"

Options:
  --tail N   Max lines to print on non-zero exit (default: 35)
  -h, --help Show this help
"""


def parse_args(argv: list[str]) -> tuple[int, list[str]]:
    tail = 35
    i = 0
    n = len(argv)

    while i < n:
        arg = argv[i]
        if arg == "--":
            i += 1
            break
        if arg in ("-h", "--help"):
            print(USAGE.strip())
            raise SystemExit(0)
        if arg == "--tail":
            if i + 1 >= n:
                print("Error: --tail requires an integer value", file=sys.stderr)
                raise SystemExit(2)
            tail = parse_positive_int(argv[i + 1], "--tail")
            i += 2
            continue
        if arg.startswith("--tail="):
            tail = parse_positive_int(arg.split("=", 1)[1], "--tail")
            i += 1
            continue
        # First non-option token starts the wrapped command
        break

    cmd = argv[i:]
    if not cmd:
        print(USAGE.strip(), file=sys.stderr)
        raise SystemExit(2)
    return tail, cmd


def parse_positive_int(val: str, flag: str) -> int:
    try:
        parsed = int(val)
    except ValueError:
        print(f"Error: {flag} expects an integer, got: {val}", file=sys.stderr)
        raise SystemExit(2)
    if parsed < 1:
        print(f"Error: {flag} must be >= 1", file=sys.stderr)
        raise SystemExit(2)
    return parsed


def clean_lines(raw_text: str) -> tuple[int, list[str]]:
    """Return (raw_line_count, cleaned_non_empty_lines)."""
    normalized = raw_text.replace("\r\n", "\n")
    raw_lines = normalized.splitlines()
    total_lines = len(raw_lines)

    cleaned: list[str] = []
    for line in raw_lines:
        # Handle carriage-return progress bar overwrites
        if "\r" in line:
            line = line.rsplit("\r", 1)[-1]
        line = ANSI_RE.sub("", line).rstrip()
        if line.strip():
            cleaned.append(line)
    return total_lines, cleaned


def extract_failure_tail(cleaned: list[str], tail: int) -> list[str]:
    """Extract recognizable failure sections if compact; otherwise take last `tail` lines."""
    if len(cleaned) <= tail:
        return cleaned

    # Check for recognizable failure section anchors from earliest to latest
    anchors = [
        idx
        for idx, line in enumerate(cleaned)
        if any(pat.search(line) for pat in FAILURE_SECTION_PATTERNS)
    ]

    if anchors:
        # Prefer the earliest anchor whose remainder fits in `tail` lines
        for idx in anchors:
            candidate = cleaned[idx:]
            if len(candidate) <= tail:
                return candidate
        # Otherwise return the tail of the failure slice from the first anchor
        return cleaned[anchors[0] :][-tail:]

    return cleaned[-tail:]


def execute_command(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    if len(cmd) == 1:
        return subprocess.run(
            cmd[0],
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    # Multi-arg execution; on Windows resolve .cmd/.bat shims cleanly
    exe = cmd[0]
    if os.name == "nt":
        resolved = shutil.which(exe)
        if resolved:
            cmd = [resolved, *cmd[1:]]
        else:
            # Fallback to shell for Windows builtins (echo, dir, etc.)
            return subprocess.run(
                subprocess.list2cmdline(cmd),
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )

    return subprocess.run(
        cmd,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    tail, cmd = parse_args(args)

    t0 = time.monotonic()
    try:
        proc = execute_command(cmd)
    except FileNotFoundError as exc:
        elapsed = time.monotonic() - t0
        msg = f"Command not found: {exc.filename or cmd[0]}"
        print(f"FAIL (exit 127, showing last 1/1 lines, {elapsed:.1f}s)")
        print(msg)
        return 127
    except KeyboardInterrupt:
        return 130

    elapsed = time.monotonic() - t0
    raw_text = (proc.stdout or b"").decode("utf-8", errors="replace")
    total_lines, cleaned = clean_lines(raw_text)

    if proc.returncode == 0:
        print(f"OK (exit 0, {total_lines} lines suppressed, {elapsed:.1f}s)")
        return 0

    selected = extract_failure_tail(cleaned, tail)
    shown = len(selected)
    print(
        f"FAIL (exit {proc.returncode}, showing last {shown}/{total_lines} lines, {elapsed:.1f}s)"
    )
    if selected:
        print("\n".join(selected))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
