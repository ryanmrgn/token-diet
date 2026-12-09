#!/usr/bin/env python3
"""Zero-dependency repository architectural mapper for token-diet."""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".next",
    ".nuxt",
    ".output",
    "dist",
    "build",
    "out",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "target",
    "vendor",
    "bower_components",
    "coverage",
    ".cache",
    ".turbo",
    ".parcel-cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".eggs",
    ".idea",
    ".vscode",
}

IGNORED_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "cargo.lock",
    "poetry.lock",
    "pipfile.lock",
    "uv.lock",
    "gemfile.lock",
    "composer.lock",
    "go.sum",
    "flake.lock",
    "pubspec.lock",
    "packages.lock.json",
    "podfile.lock",
    "shrinkwrap.yaml",
    "npm-shrinkwrap.json",
    ".ds_store",
    "thumbs.db",
}

ALLOWED_ENV_FILES = {
    ".env.example",
    ".env.template",
}

IGNORED_EXTS = {
    # Images
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".bmp",
    ".tif", ".tiff", ".avif", ".psd", ".ai", ".eps",
    # Fonts
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    # Audio / Video
    ".mp3", ".mp4", ".wav", ".ogg", ".webm", ".mov", ".avi", ".flac", ".m4a",
    # Archives / Binaries / Compiled
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
    ".pdf", ".exe", ".dll", ".so", ".dylib", ".bin", ".dat",
    ".class", ".jar", ".war", ".ear", ".pyc", ".pyo", ".pyd",
    ".wasm", ".o", ".a", ".lib", ".obj", ".pdb", ".ilk",
    ".db", ".sqlite", ".sqlite3", ".parquet", ".arrow",
    ".map",
}

IGNORED_SUFFIXES = (".min.js", ".min.css", ".bundle.js", ".d.ts.map")

JS_TS_EXTS = {".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
MAX_TEXT_BYTES = 2 * 1024 * 1024

# JS/TS regexes (matched line by line after stripping comments)
RE_JS_EXPORT_DEFAULT_FN = re.compile(
    r"^export\s+default\s+(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_DEFAULT_CLS = re.compile(
    r"^export\s+default\s+(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_DEFAULT_ANY = re.compile(
    r"^export\s+default\s+([A-Za-z_$][\w$]*)?"
)
RE_JS_EXPORT_FN = re.compile(
    r"^export\s+(?:declare\s+)?(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_CLS = re.compile(
    r"^export\s+(?:declare\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_IFACE = re.compile(
    r"^export\s+(?:declare\s+)?interface\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_TYPE = re.compile(
    r"^export\s+(?:declare\s+)?type\s+([A-Za-z_$][\w$]*)\b"
)
RE_JS_EXPORT_ENUM = re.compile(
    r"^export\s+(?:declare\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)"
)
RE_JS_EXPORT_VAR = re.compile(
    r"^export\s+(?:declare\s+)?(const|let|var)\s+([A-Za-z_$][\w$]*)\b"
)
RE_JS_TOP_FN = re.compile(
    r"^(?:async\s+)?function\*?\s+([A-Za-z_$][\w$]*)"
)
RE_JS_TOP_CLS = re.compile(
    r"^(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"
)
RE_JS_TOP_IFACE = re.compile(r"^interface\s+([A-Za-z_$][\w$]*)")
RE_JS_TOP_TYPE = re.compile(r"^type\s+([A-Za-z_$][\w$]*)\s*(?:<|=)")
RE_JS_TOP_COMPONENT = re.compile(
    r"^(?:const|let)\s+([A-Z][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\(|[A-Za-z_$][\w$]*\s*=>|React\.|memo\(|forwardRef\()"
)

# Go regexes
RE_GO_FUNC = re.compile(
    r"^func\s+(?:\(([^)]+)\)\s+)?([A-Za-z_]\w*)\s*(?:\[[^\]]+\])?\("
)
RE_GO_TYPE = re.compile(
    r"^type\s+([A-Za-z_]\w*)(?:\[[^\]]+\])?\s+(struct|interface|[^\s{=]+)"
)

# Rust regexes
RE_RS_FN = re.compile(
    r"^(pub(?:\([^)]*\))?\s+)?(?:default\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?(?:extern\s+\"[^\"]+\"\s+)?fn\s+([A-Za-z_]\w*)"
)
RE_RS_ITEM = re.compile(
    r"^(pub(?:\([^)]*\))?\s+)?(?:unsafe\s+)?(struct|enum|trait|type)\s+([A-Za-z_]\w*)"
)
RE_RS_IMPL = re.compile(
    r"^(?:unsafe\s+)?impl(?:<[^>]+>)?\s+([^{;]+)"
)


def is_ignored_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def is_ignored_file(path: Path) -> bool:
    lower_name = path.name.lower()
    if lower_name == ".env" or (
        lower_name.startswith(".env.") and lower_name not in ALLOWED_ENV_FILES
    ):
        return True
    if lower_name in IGNORED_FILENAMES:
        return True
    if any(lower_name.endswith(suf) for suf in IGNORED_SUFFIXES):
        return True
    if path.suffix.lower() in IGNORED_EXTS:
        return True
    return False


def read_text_file(path: Path) -> tuple[str, int] | None:
    """Return (text, raw_byte_size) or None if binary/unreadable/too large."""
    try:
        size = path.stat().st_size
        if size > MAX_TEXT_BYTES:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    return raw.decode("utf-8-sig", errors="replace"), size


def extract_python_symbols(source: str) -> list[str]:
    symbols: list[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        for lineno, line in enumerate(source.splitlines(), 1):
            m = re.match(r"^(async\s+def|def|class)\s+([A-Za-z_]\w*)", line)
            if m:
                symbols.append(f"L{lineno} {m.group(1)} {m.group(2)}")
        return symbols

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            all_methods = [
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            non_dunder = [
                m for m in all_methods if not (m.startswith("__") and m.endswith("__"))
            ]
            chosen = non_dunder if non_dunder else all_methods[:4]
            if chosen:
                cap = 8
                shown = chosen[:cap]
                suffix = f", +{len(chosen) - cap}" if len(chosen) > cap else ""
                symbols.append(
                    f"L{node.lineno} class {node.name}: {', '.join(shown)}{suffix}"
                )
            else:
                symbols.append(f"L{node.lineno} class {node.name}")
        elif isinstance(node, ast.FunctionDef):
            symbols.append(f"L{node.lineno} def {node.name}")
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.append(f"L{node.lineno} async def {node.name}")
    return symbols


def strip_c_style_comments_preserve_lines(lines: list[str]) -> list[str]:
    """Strip /* ... */ and // comments while preserving exact 1:1 line count."""
    cleaned: list[str] = []
    in_block = False
    for line in lines:
        out: list[str] = []
        i = 0
        n = len(line)
        in_str: str | None = None
        while i < n:
            ch = line[i]
            nxt = line[i + 1] if i + 1 < n else ""
            if in_block:
                if ch == "*" and nxt == "/":
                    in_block = False
                    i += 2
                else:
                    i += 1
            elif in_str:
                out.append(ch)
                if ch == "\\" and i + 1 < n:
                    out.append(nxt)
                    i += 2
                else:
                    if ch == in_str:
                        in_str = None
                    i += 1
            else:
                if ch == "/" and nxt == "*":
                    in_block = True
                    i += 2
                elif ch == "/" and nxt == "/":
                    break
                elif ch in ('"', "'", "`"):
                    in_str = ch
                    out.append(ch)
                    i += 1
                else:
                    out.append(ch)
                    i += 1
        cleaned.append("".join(out))
    return cleaned


def extract_js_ts_symbols(source: str) -> list[str]:
    symbols: list[str] = []
    lines = strip_c_style_comments_preserve_lines(source.splitlines())
    for lineno, raw_line in enumerate(lines, 1):
        if not raw_line or raw_line[0].isspace():
            continue
        line = raw_line.rstrip()

        if m := RE_JS_EXPORT_DEFAULT_FN.match(line):
            symbols.append(f"L{lineno} export default function {m.group(1)}")
        elif m := RE_JS_EXPORT_DEFAULT_CLS.match(line):
            symbols.append(f"L{lineno} export default class {m.group(1)}")
        elif m := RE_JS_EXPORT_DEFAULT_ANY.match(line):
            target = f" {m.group(1)}" if m.group(1) else ""
            symbols.append(f"L{lineno} export default{target}")
        elif m := RE_JS_EXPORT_FN.match(line):
            symbols.append(f"L{lineno} export function {m.group(1)}")
        elif m := RE_JS_EXPORT_CLS.match(line):
            symbols.append(f"L{lineno} export class {m.group(1)}")
        elif m := RE_JS_EXPORT_IFACE.match(line):
            symbols.append(f"L{lineno} export interface {m.group(1)}")
        elif m := RE_JS_EXPORT_TYPE.match(line):
            symbols.append(f"L{lineno} export type {m.group(1)}")
        elif m := RE_JS_EXPORT_ENUM.match(line):
            symbols.append(f"L{lineno} export enum {m.group(1)}")
        elif m := RE_JS_EXPORT_VAR.match(line):
            symbols.append(f"L{lineno} export {m.group(1)} {m.group(2)}")
        elif m := RE_JS_TOP_FN.match(line):
            symbols.append(f"L{lineno} function {m.group(1)}")
        elif m := RE_JS_TOP_CLS.match(line):
            symbols.append(f"L{lineno} class {m.group(1)}")
        elif m := RE_JS_TOP_IFACE.match(line):
            symbols.append(f"L{lineno} interface {m.group(1)}")
        elif m := RE_JS_TOP_TYPE.match(line):
            symbols.append(f"L{lineno} type {m.group(1)}")
        elif m := RE_JS_TOP_COMPONENT.match(line):
            symbols.append(f"L{lineno} const {m.group(1)}")
    return symbols


def extract_go_symbols(source: str) -> list[str]:
    symbols: list[str] = []
    lines = strip_c_style_comments_preserve_lines(source.splitlines())
    for lineno, raw_line in enumerate(lines, 1):
        if not raw_line or raw_line[0].isspace():
            continue
        if m := RE_GO_FUNC.match(raw_line):
            recv, name = m.group(1), m.group(2)
            if recv:
                parts = recv.strip().split()
                recv_type = parts[-1] if parts else recv.strip()
                symbols.append(f"L{lineno} func ({recv_type}) {name}")
            else:
                symbols.append(f"L{lineno} func {name}")
        elif m := RE_GO_TYPE.match(raw_line):
            symbols.append(f"L{lineno} type {m.group(1)} {m.group(2)}")
    return symbols


def extract_rust_symbols(source: str) -> list[str]:
    symbols: list[str] = []
    lines = strip_c_style_comments_preserve_lines(source.splitlines())
    brace_depth = 0
    in_impl = False
    for lineno, raw_line in enumerate(lines, 1):
        stripped = raw_line.strip()
        if brace_depth == 0 and stripped:
            if m := RE_RS_IMPL.match(stripped):
                target = re.split(r"\bwhere\b", m.group(1), maxsplit=1)[0].strip()
                target = re.sub(r"\s+", " ", target)
                symbols.append(f"L{lineno} impl {target}")
                in_impl = True
            elif m := RE_RS_ITEM.match(stripped):
                pub = "pub " if m.group(1) else ""
                symbols.append(f"L{lineno} {pub}{m.group(2)} {m.group(3)}")
            elif m := RE_RS_FN.match(stripped):
                pub = "pub " if m.group(1) else ""
                symbols.append(f"L{lineno} {pub}fn {m.group(2)}")
        elif brace_depth == 1 and in_impl and stripped:
            if m := RE_RS_FN.match(stripped):
                pub = "pub " if m.group(1) else ""
                symbols.append(f"L{lineno} {pub}fn {m.group(2)}")

        brace_depth += stripped.count("{") - stripped.count("}")
        if brace_depth <= 0:
            brace_depth = 0
            in_impl = False
    return symbols


def extract_symbols(path: Path, source: str) -> list[str]:
    ext = path.suffix.lower()
    if ext == ".py":
        return extract_python_symbols(source)
    if ext in JS_TS_EXTS:
        return extract_js_ts_symbols(source)
    if ext == ".go":
        return extract_go_symbols(source)
    if ext == ".rs":
        return extract_rust_symbols(source)
    return []


def parse_exts(ext_arg: str | None) -> set[str] | None:
    if not ext_arg:
        return None
    exts: set[str] = set()
    for part in ext_arg.split(","):
        p = part.strip().lower()
        if not p:
            continue
        if not p.startswith("."):
            p = "." + p
        exts.add(p)
    return exts or None


def collect_files(root: Path, ext_filter: set[str] | None) -> list[Path]:
    if root.is_file():
        if ext_filter and root.suffix.lower() not in ext_filter:
            return []
        return [root]

    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        dirnames[:] = sorted(d for d in dirnames if not is_ignored_dir(d))
        base = Path(dirpath)
        for fname in sorted(filenames):
            fpath = base / fname
            if is_ignored_file(fpath):
                continue
            if ext_filter and fpath.suffix.lower() not in ext_filter:
                continue
            files.append(fpath)
    return files


def estimate_tokens(char_count: int) -> int:
    return max(1, (char_count + 3) // 4) if char_count > 0 else 0


def collect_changed_files(
    root: Path, ext_filter: set[str] | None
) -> list[Path] | None:
    """Return modified/untracked files via git status, or None if not a git repo."""
    cwd = root.parent if root.is_file() else root
    top = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if top.returncode != 0:
        return None
    git_root = Path(top.stdout.strip()).resolve()

    rel_scope = "."
    if root.is_file():
        rel_scope = root.name
    proc = subprocess.run(
        ["git", "-C", str(cwd), "status", "--porcelain", "-z", "-uall", "--", rel_scope],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        return None

    raw = proc.stdout
    tokens = raw.split(b"\x00")
    candidates: list[Path] = []
    seen: set[Path] = set()
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if len(entry) < 4:
            continue
        status = entry[:2].decode("ascii", errors="replace")
        rel_path = entry[3:].decode("utf-8", errors="replace")
        # For rename/copy entries in -z mode, the next token is the original path
        if "R" in status or "C" in status:
            i += 1
        if "D" in status:
            continue
        fpath = (git_root / rel_path).resolve()
        if fpath in seen or not fpath.is_file():
            continue
        try:
            rel_to_target = fpath.relative_to(cwd)
        except ValueError:
            continue
        if any(is_ignored_dir(part) for part in rel_to_target.parts[:-1]):
            continue
        if is_ignored_file(fpath):
            continue
        if ext_filter and fpath.suffix.lower() not in ext_filter:
            continue
        seen.add(fpath)
        candidates.append(fpath)

    candidates.sort(key=lambda p: p.relative_to(cwd).as_posix())
    return candidates


def build_map(
    root: Path,
    max_files: int,
    max_symbols: int,
    ext_filter: set[str] | None,
    files_override: list[Path] | None = None,
) -> tuple[str, int, int, int]:
    """Return (map_text, mapped_files, total_files, raw_chars)."""
    all_files = (
        files_override
        if files_override is not None
        else collect_files(root, ext_filter)
    )
    base_dir = root.parent if root.is_file() else root

    out_lines: list[str] = []
    raw_chars = 0
    valid_files = 0
    mapped_files = 0

    for fpath in all_files:
        res = read_text_file(fpath)
        if res is None:
            continue
        text, _ = res
        valid_files += 1
        raw_chars += len(text)

        if mapped_files >= max_files:
            continue
        mapped_files += 1

        rel = fpath.relative_to(base_dir).as_posix()
        line_count = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        out_lines.append(f"{rel} ({line_count}L)")

        symbols = extract_symbols(fpath, text)
        if symbols:
            shown = symbols[:max_symbols]
            out_lines.extend(shown)
            if len(symbols) > max_symbols:
                out_lines.append(f"... +{len(symbols) - max_symbols} symbols")

    omitted = valid_files - mapped_files
    if omitted > 0:
        out_lines.append(
            f"# ... {omitted} more files omitted (use --max-files or --ext)"
        )

    return "\n".join(out_lines), mapped_files, valid_files, raw_chars


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="repo_map.py",
        description="Generate a compact architectural map of a repository.",
    )
    parser.add_argument("path", nargs="?", default=".", help="Target path (default: .)")
    parser.add_argument(
        "--max-files", type=int, default=120, help="Max files to include (default: 120)"
    )
    parser.add_argument(
        "--max-symbols",
        type=int,
        default=12,
        help="Max symbols per file (default: 12)",
    )
    parser.add_argument(
        "--ext",
        default=None,
        help="Comma-separated extensions filter, e.g. .ts,.tsx,.py",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print file count and estimated token savings vs raw repo",
    )
    parser.add_argument(
        "--changed",
        action="store_true",
        help="Map only git-modified and untracked files",
    )

    args = parser.parse_args(argv)
    target = Path(args.path).resolve()
    if not target.exists():
        print(f"Error: path not found: {args.path}", file=sys.stderr)
        return 1

    t0 = time.monotonic()
    ext_filter = parse_exts(args.ext)

    files_override: list[Path] | None = None
    if args.changed:
        files_override = collect_changed_files(target, ext_filter)
        if files_override is None:
            print(f"Error: not a git repository: {args.path}", file=sys.stderr)
            return 1
        if not files_override:
            print("# no changed files")
            return 0

    map_text, mapped_files, total_files, raw_chars = build_map(
        target,
        max(1, args.max_files),
        max(0, args.max_symbols),
        ext_filter,
        files_override=files_override,
    )
    elapsed = time.monotonic() - t0

    if map_text:
        print(map_text)
    else:
        print("# (no matching source files found)")

    if args.stats:
        map_tokens = estimate_tokens(len(map_text))
        raw_tokens = estimate_tokens(raw_chars)
        if map_tokens > 0 and raw_tokens > 0:
            ratio = raw_tokens / map_tokens
            saved_pct = max(0.0, (1.0 - (map_tokens / raw_tokens)) * 100.0)
            savings = f"{ratio:.1f}x smaller, {saved_pct:.1f}% saved"
        else:
            savings = "n/a"
        print(
            f"# stats: {mapped_files}/{total_files} files | "
            f"map ~{map_tokens} tok vs raw ~{raw_tokens} tok ({savings}) | {elapsed:.2f}s"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
