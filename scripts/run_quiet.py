#!/usr/bin/env python3
"""Zero-dependency quiet command runner with root-cause preservation & dedup."""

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
    re.compile(r"^error(\[E\d+\])?:", re.IGNORECASE),
    re.compile(r"\berror TS\d+:"),
    re.compile(r"^\s*●\s+"),
    re.compile(r"^(ERROR|FAILED|FATAL|PANIC)\b", re.IGNORECASE),
    re.compile(r"\b(TypeError|ReferenceError|SyntaxError|AssertionError|ValueError|RuntimeError|AttributeError|KeyError|ImportError):"),
]

RE_LINE_COL = re.compile(r":\d+:\d+")
RE_COLON_LINE = re.compile(r":\d+\b")
RE_WORD_LINE = re.compile(r"\bline\s+\d+\b", re.IGNORECASE)
RE_WORD_COL = re.compile(r"\bcol(?:umn)?\s+\d+\b", re.IGNORECASE)
RE_HEX_ADDR = re.compile(r"\b0x[0-9a-fA-F]+\b")
RE_BRACKET_NUM = re.compile(r"\[\d+\]")

USAGE = """Usage:
  python run_quiet.py [--head 15] [--tail 20] -- <command...>
  python run_quiet.py [--head 15] [--tail 20] "<shell command>"

Options:
  --head N   Lines preserved from first root error marker on failure (default: 15)
  --tail N   Final summary lines preserved on failure (default: 20)
  -h, --help Show this help
"""


def parse_args(argv: list[str]) -> tuple[int, int, list[str]]:
    head = 15
    tail = 20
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
        if arg == "--head":
            if i + 1 >= n:
                print("Error: --head requires an integer value", file=sys.stderr)
                raise SystemExit(2)
            head = parse_positive_int(argv[i + 1], "--head")
            i += 2
            continue
        if arg.startswith("--head="):
            head = parse_positive_int(arg.split("=", 1)[1], "--head")
            i += 1
            continue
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
    return head, tail, cmd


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
        if "\r" in line:
            line = line.rsplit("\r", 1)[-1]
        line = ANSI_RE.sub("", line).rstrip()
        if line.strip():
            cleaned.append(line)
    return total_lines, cleaned


def normalize_for_dedup(line: str) -> str:
    s = line.strip()
    s = RE_LINE_COL.sub(":<N>:<N>", s)
    s = RE_COLON_LINE.sub(":<N>", s)
    s = RE_WORD_LINE.sub("line <N>", s)
    s = RE_WORD_COL.sub("col <N>", s)
    s = RE_HEX_ADDR.sub("0x<HEX>", s)
    s = RE_BRACKET_NUM.sub("[<N>]", s)
    return s


def deduplicate_lines(lines: list[str]) -> list[str]:
    """Collapse consecutive and repeated near-identical lines into `<line> (xN similar)`."""
    if not lines:
        return []

    # First pass: count global occurrences for substantive lines (len >= 12)
    counts: dict[str, int] = {}
    keys: list[str] = []
    for line in lines:
        key = normalize_for_dedup(line)
        keys.append(key)
        if len(key) >= 12:
            counts[key] = counts.get(key, 0) + 1

    out: list[str] = []
    seen_global: set[str] = set()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        key = keys[i]

        if len(key) >= 12 and counts.get(key, 0) > 1:
            if key not in seen_global:
                seen_global.add(key)
                out.append(f"{line} (x{counts[key]} similar)")
            i += 1
            continue

        # Short lines: collapse only consecutive duplicates
        j = i + 1
        while j < n and keys[j] == key:
            j += 1
        run_len = j - i
        if run_len > 1:
            out.append(f"{line} (x{run_len} similar)")
        else:
            out.append(line)
        i = j

    return out


def extract_failure_view(cleaned: list[str], head: int, tail: int) -> list[str]:
    """Deduplicate errors and preserve both root-cause head and final summary tail."""
    deduped = deduplicate_lines(cleaned)
    if not deduped:
        return []

    # Find first recognizable error/traceback/FAIL marker
    first_err_idx: int | None = None
    for idx, line in enumerate(deduped):
        if any(pat.search(line) for pat in FAILURE_SECTION_PATTERNS):
            first_err_idx = idx
            break

    if first_err_idx is not None:
        relevant = deduped[first_err_idx:]
        if len(relevant) <= head + tail:
            return relevant
        omitted = len(relevant) - head - tail
        return (
            relevant[:head]
            + [f"... ({omitted} middle lines omitted) ..."]
            + relevant[-tail:]
        )

    # No explicit error marker found: show tail (or head+tail if very long)
    if len(deduped) <= tail:
        return deduped
    return deduped[-tail:]


def execute_command(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    if len(cmd) == 1:
        return subprocess.run(
            cmd[0],
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    exe = cmd[0]
    if os.name == "nt":
        resolved = shutil.which(exe)
        if resolved:
            cmd = [resolved, *cmd[1:]]
        else:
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
    head, tail, cmd = parse_args(args)

    t0 = time.monotonic()
    try:
        proc = execute_command(cmd)
    except FileNotFoundError as exc:
        elapsed = time.monotonic() - t0
        msg = f"Command not found: {exc.filename or cmd[0]}"
        print(f"FAIL (exit 127, showing 1/1 lines, {elapsed:.1f}s)")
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

    selected = extract_failure_view(cleaned, head, tail)
    shown = len(selected)
    print(
        f"FAIL (exit {proc.returncode}, showing {shown}/{total_lines} lines, {elapsed:.1f}s)"
    )
    if selected:
        print("\n".join(selected))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
