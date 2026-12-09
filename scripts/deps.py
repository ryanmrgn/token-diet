#!/usr/bin/env python3
"""Zero-dependency blast-radius / dependency analyzer for token-diet."""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _diet_common import (  # noqa: E402
    find_git_root,
    iter_repo_files,
    load_dietignore,
    read_text_file,
)

JS_TS_EXTS = {".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
JS_PROBE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".json", ".css")

RE_JS_IMPORT = re.compile(
    r"""\bimport\s+(?:type\s+)?(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""
)
RE_JS_EXPORT_FROM = re.compile(
    r"""\bexport\s+(?:type\s+)?(?:\*(?:\s+as\s+[A-Za-z_$][\w$]*)?|\{[\s\S]*?\})\s+from\s+["']([^"']+)["']"""
)
RE_JS_REQUIRE = re.compile(r"""\brequire\(\s*["']([^"']+)["']\s*\)""")
RE_JS_DYNAMIC_IMPORT = re.compile(r"""\bimport\(\s*["']([^"']+)["']\s*\)""")


def strip_c_comments(source: str) -> str:
    out: list[str] = []
    i = 0
    n = len(source)
    in_block = False
    in_line = False
    in_str: str | None = None
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
        elif in_line:
            if ch == "\n":
                in_line = False
                out.append("\n")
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
                in_line = True
                i += 2
            elif ch in ('"', "'", "`"):
                in_str = ch
                out.append(ch)
                i += 1
            else:
                out.append(ch)
                i += 1
    return "".join(out)


def _probe_python_module(base: Path, parts: list[str], known: set[Path]) -> Path | None:
    if not parts:
        return None
    cand_file = (base.joinpath(*parts)).with_suffix(".py").resolve()
    if cand_file in known:
        return cand_file
    cand_pkg = (base.joinpath(*parts) / "__init__.py").resolve()
    if cand_pkg in known:
        return cand_pkg
    return None


def resolve_python_imports(
    src_file: Path, source: str, repo_root: Path, known: set[Path]
) -> set[Path]:
    resolved: set[Path] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return resolved

    # Build ancestor search roots from src_file.parent up to repo_root
    search_roots: list[Path] = []
    cur = src_file.parent
    while True:
        search_roots.append(cur)
        if cur == repo_root or cur.parent == cur:
            break
        cur = cur.parent
    if repo_root not in search_roots:
        search_roots.append(repo_root)
    src_sub = repo_root / "src"
    if src_sub.is_dir() and src_sub not in search_roots:
        search_roots.append(src_sub)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                for root in search_roots:
                    hit = _probe_python_module(root, parts, known)
                    if hit and hit != src_file:
                        resolved.add(hit)
                        break
        elif isinstance(node, ast.ImportFrom):
            level = node.level or 0
            mod_parts = node.module.split(".") if node.module else []
            alias_names = [a.name for a in node.names if a.name != "*"]

            if level > 0:
                base = src_file.parent
                for _ in range(level - 1):
                    base = base.parent
                if mod_parts:
                    hit = _probe_python_module(base, mod_parts, known)
                    if hit and hit != src_file:
                        resolved.add(hit)
                for name in alias_names:
                    hit = _probe_python_module(base, mod_parts + [name], known)
                    if hit and hit != src_file:
                        resolved.add(hit)
            else:
                for root in search_roots:
                    found_any = False
                    if mod_parts:
                        hit = _probe_python_module(root, mod_parts, known)
                        if hit and hit != src_file:
                            resolved.add(hit)
                            found_any = True
                    for name in alias_names:
                        hit = _probe_python_module(root, mod_parts + [name], known)
                        if hit and hit != src_file:
                            resolved.add(hit)
                            found_any = True
                    if found_any:
                        break

    return resolved


def _probe_js_path(cand: Path, known: set[Path]) -> Path | None:
    resolved = cand.resolve()
    if resolved in known:
        return resolved

    # Handle TS ESM imports written with .js/.jsx pointing to .ts/.tsx
    if cand.suffix.lower() in (".js", ".jsx", ".mjs", ".cjs"):
        stem_path = cand.with_suffix("")
        for alt_ext in (".ts", ".tsx", ".mts", ".cts"):
            alt = stem_path.with_suffix(alt_ext).resolve()
            if alt in known:
                return alt

    # Try appending standard JS/TS extensions
    for ext in JS_PROBE_EXTS:
        p = Path(str(cand) + ext).resolve()
        if p in known:
            return p

    # Try index files inside directory
    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
        p = (cand / f"index{ext}").resolve()
        if p in known:
            return p
    return None


def _alias_roots_for(src_file: Path, repo_root: Path) -> list[Path]:
    """Candidate roots for '@/' and '~/' aliases (nearest src/ dir first)."""
    roots: list[Path] = []
    cur = src_file.parent
    while True:
        if cur.name == "src":
            roots.append(cur)
        else:
            cand_src = cur / "src"
            if cand_src.is_dir() and cand_src not in roots:
                roots.append(cand_src)
        if cur == repo_root or cur.parent == cur:
            break
        cur = cur.parent
    if repo_root not in roots:
        roots.append(repo_root)
    return roots


def resolve_js_ts_imports(
    src_file: Path, source: str, repo_root: Path, known: set[Path]
) -> set[Path]:
    cleaned = strip_c_comments(source)
    specs: list[str] = []
    for pat in (RE_JS_IMPORT, RE_JS_EXPORT_FROM, RE_JS_REQUIRE, RE_JS_DYNAMIC_IMPORT):
        specs.extend(pat.findall(cleaned))

    resolved: set[Path] = set()
    alias_roots: list[Path] | None = None

    for spec in specs:
        spec = spec.strip()
        if not spec:
            continue
        hit: Path | None = None
        if spec.startswith(("./", "../")) or spec in (".", ".."):
            hit = _probe_js_path(src_file.parent / spec, known)
        elif spec.startswith(("@/", "~/")):
            sub = spec[2:]
            if alias_roots is None:
                alias_roots = _alias_roots_for(src_file, repo_root)
            for root in alias_roots:
                hit = _probe_js_path(root / sub, known)
                if hit:
                    break
        if hit and hit != src_file:
            resolved.add(hit)

    return resolved


def resolve_file_imports(
    src_file: Path, source: str, repo_root: Path, known: set[Path]
) -> set[Path]:
    ext = src_file.suffix.lower()
    if ext == ".py":
        return resolve_python_imports(src_file, source, repo_root, known)
    if ext in JS_TS_EXTS:
        return resolve_js_ts_imports(src_file, source, repo_root, known)
    return set()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="deps.py",
        description="Analyze local imports and reverse dependents (blast radius) of a file.",
    )
    parser.add_argument("target_file", help="Target source file to inspect")
    parser.add_argument(
        "repo_root",
        nargs="?",
        default=None,
        help="Repository root (default: git root or current directory)",
    )

    args = parser.parse_args(argv)
    target = Path(args.target_file).resolve()
    if not target.is_file():
        print(f"Error: file not found: {args.target_file}", file=sys.stderr)
        return 1

    if args.repo_root:
        repo_root = Path(args.repo_root).resolve()
        if not repo_root.is_dir():
            print(f"Error: repo root not found: {args.repo_root}", file=sys.stderr)
            return 1
    else:
        repo_root = find_git_root(target) or Path.cwd().resolve()
        try:
            target.relative_to(repo_root)
        except ValueError:
            repo_root = target.parent

    dietignore = load_dietignore(repo_root)
    files = iter_repo_files(repo_root, None, dietignore)
    known = {f.resolve() for f in files}
    known.add(target)

    def rel(p: Path) -> str:
        try:
            return p.relative_to(repo_root).as_posix()
        except ValueError:
            return p.as_posix()

    # Forward imports of target
    target_res = read_text_file(target)
    target_imports: set[Path] = set()
    if target_res is not None:
        target_imports = resolve_file_imports(target, target_res[0], repo_root, known)

    # Reverse dependents (imported_by)
    imported_by: set[Path] = set()
    relevant_exts = {".py"} | JS_TS_EXTS
    for fpath in files:
        rf = fpath.resolve()
        if rf == target or rf.suffix.lower() not in relevant_exts:
            continue
        res = read_text_file(rf)
        if res is None:
            continue
        deps = resolve_file_imports(rf, res[0], repo_root, known)
        if target in deps:
            imported_by.add(rf)

    sorted_imports = sorted(rel(p) for p in target_imports)
    sorted_by = sorted(rel(p) for p in imported_by)

    print(f"target: {rel(target)}")
    print(f"imports ({len(sorted_imports)}):")
    for item in sorted_imports:
        print(item)
    print(f"imported_by ({len(sorted_by)}):")
    for item in sorted_by:
        print(item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
