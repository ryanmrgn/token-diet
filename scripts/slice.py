#!/usr/bin/env python3
"""Zero-dependency surgical symbol and line-range extractor for token-diet."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

JS_TS_EXTS = {".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
RANGE_RE = re.compile(r"^(\d+)-(\d+)$")

USAGE = """Usage:
  python slice.py <file> <symbol_name>
  python slice.py <file> <start>-<end>
"""


def read_lines(path: Path) -> list[str]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    return text.splitlines()


def format_slice(lines: list[str], start: int, end: int) -> str:
    return "\n".join(f"L{n}: {lines[n - 1]}" for n in range(start, end + 1))


def find_python_symbol(source: str, symbol: str) -> tuple[int, int] | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    def span(node: ast.AST) -> tuple[int, int]:
        decs = getattr(node, "decorator_list", [])
        start = min([node.lineno] + [d.lineno for d in decs])
        end = getattr(node, "end_lineno", node.lineno) or node.lineno
        return start, end

    # Support dotted ClassName.method lookup
    if "." in symbol:
        cls_name, method_name = symbol.split(".", 1)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                for child in node.body:
                    if (
                        isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and child.name == method_name
                    ):
                        return span(child)
        return None

    # Exact top-level match first
    for node in tree.body:
        if (
            isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == symbol
        ):
            return span(node)

    # Fallback: method inside a top-level class
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if (
                    isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and child.name == symbol
                ):
                    return span(child)

    return None


def list_python_top_symbols(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    return [
        node.name
        for node in tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def scan_code_tokens(
    line: str, in_block_comment: bool
) -> tuple[str, bool]:
    """Strip strings and comments from a single C-style line, returning (code_only, in_block_comment)."""
    out: list[str] = []
    i = 0
    n = len(line)
    in_str: str | None = None
    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
        elif in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
            else:
                if ch == in_str:
                    in_str = None
                i += 1
        else:
            if ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
            elif ch == "/" and nxt == "/":
                break
            elif ch in ('"', "'", "`"):
                in_str = ch
                i += 1
            else:
                out.append(ch)
                i += 1
    return "".join(out), in_block_comment


def expand_c_like_block(lines: list[str], start_idx: int, ext: str) -> tuple[int, int]:
    """Given 0-based start_idx of a declaration, return 1-based (start, end) inclusive."""
    # Include contiguous leading decorators/attributes directly above declaration
    begin = start_idx
    while begin > 0:
        prev = lines[begin - 1].strip()
        if ext == ".rs" and prev.startswith("#["):
            begin -= 1
        elif ext in JS_TS_EXTS and prev.startswith("@"):
            begin -= 1
        else:
            break

    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    seen_brace = False
    seen_paren_body = False
    in_block_comment = False
    n_lines = len(lines)

    for idx in range(start_idx, n_lines):
        code, in_block_comment = scan_code_tokens(lines[idx], in_block_comment)
        stripped = code.strip()

        for ch in code:
            if ch == "{":
                brace_depth += 1
                seen_brace = True
            elif ch == "}":
                brace_depth = max(0, brace_depth - 1)
            elif ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth = max(0, bracket_depth - 1)

        if idx == start_idx and not seen_brace and "=>" in code and paren_depth > 0:
            seen_paren_body = True

        # Keep scanning if line clearly continues onto next line
        nxt = lines[idx + 1].strip() if idx + 1 < n_lines else ""
        if (
            brace_depth == 0
            and paren_depth == 0
            and bracket_depth == 0
            and not in_block_comment
            and (stripped.endswith(("=", "=>", "|", "&", ",")) or nxt.startswith("{"))
        ):
            continue

        # Finished a braced block (function/class/interface/struct/impl/block arrow)
        if seen_brace and brace_depth == 0 and paren_depth == 0 and bracket_depth == 0:
            return begin + 1, idx + 1

        # Finished a parenthesized arrow return (e.g. React component returning JSX)
        if seen_paren_body and paren_depth == 0 and brace_depth == 0 and bracket_depth == 0:
            return begin + 1, idx + 1

        # Single-line or non-braced statement (type alias, single-line const/export)
        if (
            not seen_brace
            and not seen_paren_body
            and brace_depth == 0
            and paren_depth == 0
            and bracket_depth == 0
            and not in_block_comment
        ):
            if stripped.endswith(";"):
                return begin + 1, idx + 1
            if stripped.endswith(":"):
                continue
            if nxt.startswith(("|", "&")):
                continue
            if idx > start_idx or (
                not stripped.startswith(("function ", "export function ", "export default function ", "class ", "export class ", "func ", "impl "))
            ):
                return begin + 1, idx + 1

    return begin + 1, n_lines


def find_c_like_symbol(lines: list[str], symbol: str, ext: str) -> tuple[int, int] | None:
    esc = re.escape(symbol)

    if ext in JS_TS_EXTS:
        patterns = [
            re.compile(rf"^(?:export\s+(?:default\s+)?)?(?:declare\s+)?(?:async\s+)?function\*?\s+{esc}\b"),
            re.compile(rf"^(?:export\s+(?:default\s+)?)?(?:declare\s+)?(?:abstract\s+)?class\s+{esc}\b"),
            re.compile(rf"^(?:export\s+)?(?:declare\s+)?interface\s+{esc}\b"),
            re.compile(rf"^(?:export\s+)?(?:declare\s+)?type\s+{esc}\b"),
            re.compile(rf"^(?:export\s+)?(?:declare\s+)?(?:const\s+)?enum\s+{esc}\b"),
            re.compile(rf"^(?:export\s+)?(?:declare\s+)?(?:const|let|var)\s+{esc}\b"),
            re.compile(rf"^\s+(?:public\s+|private\s+|protected\s+|static\s+|async\s+|readonly\s+|override\s+|get\s+|set\s+)*{esc}\s*(?:<[^>]*>)?\("),
        ]
    elif ext == ".go":
        if "." in symbol:
            recv, meth = symbol.split(".", 1)
            patterns = [
                re.compile(rf"^func\s+\([^)]*\b{re.escape(recv)}\)\s+{re.escape(meth)}\b"),
            ]
        else:
            patterns = [
                re.compile(rf"^func\s+(?:\([^)]+\)\s+)?{esc}\b"),
                re.compile(rf"^type\s+{esc}\b"),
            ]
    elif ext == ".rs":
        patterns = [
            re.compile(rf"^(?:pub(?:\([^)]*\))?\s+)?(?:default\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?(?:extern\s+\"[^\"]+\"\s+)?fn\s+{esc}\b"),
            re.compile(rf"^(?:pub(?:\([^)]*\))?\s+)?(?:unsafe\s+)?(?:struct|enum|trait|type)\s+{esc}\b"),
            re.compile(rf"^\s+(?:pub(?:\([^)]*\))?\s+)?(?:default\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+{esc}\b"),
            re.compile(rf"^(?:unsafe\s+)?impl(?:<[^>]+>)?\s+(?:[^{{;]*\s+for\s+)?{esc}\b"),
        ]
    else:
        patterns = [
            re.compile(rf"^\s*(?:export\s+)?(?:public\s+|private\s+|pub\s+)?(?:async\s+)?(?:def|fn|func|function|class|struct|interface|type|enum)\s+{esc}\b"),
        ]

    # Prefer earlier (higher-priority) patterns; skip lines inside block comments
    cleaned_lines: list[str] = []
    in_block = False
    for line in lines:
        code, in_block = scan_code_tokens(line, in_block)
        cleaned_lines.append(code)

    for pat in patterns:
        for idx, code in enumerate(cleaned_lines):
            if pat.match(code):
                return expand_c_like_block(lines, idx, ext)
    return None


def list_c_like_top_symbols(lines: list[str], ext: str) -> list[str]:
    names: list[str] = []
    in_block = False
    for line in lines:
        code, in_block = scan_code_tokens(line, in_block)
        if not code or code[0].isspace():
            continue
        m = None
        if ext in JS_TS_EXTS:
            m = re.match(
                r"^(?:export\s+(?:default\s+)?)?(?:declare\s+)?(?:async\s+|abstract\s+|const\s+)?(?:function\*?|class|interface|type|enum|const|let|var)\s+([A-Za-z_$][\w$]*)",
                code,
            )
        elif ext == ".go":
            m = re.match(r"^func\s+(?:\([^)]+\)\s+)?([A-Za-z_]\w*)", code) or re.match(
                r"^type\s+([A-Za-z_]\w*)", code
            )
        elif ext == ".rs":
            m = re.match(
                r"^(?:pub(?:\([^)]*\))?\s+)?(?:default\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?(?:fn|struct|enum|trait|type)\s+([A-Za-z_]\w*)",
                code,
            )
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    if len(args) == 1 and args[0] in ("-h", "--help"):
        print(USAGE.strip())
        return 0
    if len(args) != 2:
        print(USAGE.strip(), file=sys.stderr)
        return 2

    file_arg, target = args
    path = Path(file_arg)
    if not path.is_file():
        print(f"Error: file not found: {file_arg}", file=sys.stderr)
        return 1

    lines = read_lines(path)
    total = len(lines)

    # Line-range mode: <start>-<end>
    if m := RANGE_RE.match(target):
        start = int(m.group(1))
        end = int(m.group(2))
        if start < 1 or end < start:
            print(f"Error: invalid line range: {target}", file=sys.stderr)
            return 1
        if start > total:
            print(
                f"Error: start line {start} exceeds file length ({total}L)",
                file=sys.stderr,
            )
            return 1
        end = min(end, total)
        print(format_slice(lines, start, end))
        return 0

    ext = path.suffix.lower()
    if ext == ".py":
        source = "\n".join(lines)
        span = find_python_symbol(source, target)
        if span:
            print(format_slice(lines, span[0], span[1]))
            return 0
        top = list_python_top_symbols(source)[:10]
    else:
        span = find_c_like_symbol(lines, target, ext)
        if span:
            print(format_slice(lines, span[0], span[1]))
            return 0
        top = list_c_like_top_symbols(lines, ext)[:10]

    avail = ", ".join(top) if top else "(none)"
    print(f"Symbol '{target}' not found in {file_arg}. Top-level symbols: {avail}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
