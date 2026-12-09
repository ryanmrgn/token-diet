#!/usr/bin/env python3
"""Shared ignore rules, .dietignore matcher, and text helpers for token-diet."""

from __future__ import annotations

import os
import re
import subprocess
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
MAX_TEXT_BYTES = 2 * 1024 * 1024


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


def estimate_tokens(char_count: int) -> int:
    return max(1, (char_count + 3) // 4) if char_count > 0 else 0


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


def find_git_root(path: Path) -> Path | None:
    cwd = path.parent if path.is_file() else path
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError:
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    return Path(proc.stdout.strip()).resolve()


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a gitignore-style glob segment/path into a compiled regex."""
    out: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            j = i + 1
            if j < n and pattern[j] in ("!", "^"):
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape(ch))
                i += 1
            else:
                body = pattern[i + 1 : j]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append(f"[{body}]")
                i = j + 1
        else:
            out.append(re.escape(ch))
            i += 1
    return re.compile("^" + "".join(out) + "$")


class _Rule:
    __slots__ = ("negated", "dir_only", "anchored", "has_slash", "regex")

    def __init__(self, raw: str) -> None:
        s = raw.strip()
        self.negated = s.startswith("!")
        if self.negated:
            s = s[1:]
        self.dir_only = s.endswith("/")
        if self.dir_only:
            s = s.rstrip("/")
        self.anchored = s.startswith("/")
        if self.anchored:
            s = s.lstrip("/")
        self.has_slash = "/" in s
        self.regex = _glob_to_regex(s)

    def match_path(self, rel_posix: str, is_dir: bool) -> bool:
        if self.dir_only and not is_dir:
            parts = rel_posix.split("/")
            for idx in range(1, len(parts)):
                if self._match_exact("/".join(parts[:idx])):
                    return True
            return False
        if self._match_exact(rel_posix):
            return True
        if not is_dir and not self.negated:
            parts = rel_posix.split("/")
            for idx in range(1, len(parts)):
                if self._match_exact("/".join(parts[:idx])):
                    return True
        return False

    def _match_exact(self, rel_posix: str) -> bool:
        if self.anchored or self.has_slash:
            return bool(self.regex.match(rel_posix))
        # Basename or any segment match for unanchored simple globs
        return bool(self.regex.match(rel_posix.rsplit("/", 1)[-1]))


class DietIgnore:
    """Gitignore-style matcher loaded from .dietignore files."""

    def __init__(self, rules: list[_Rule] | None = None) -> None:
        self._rules: list[_Rule] = rules or []

    @property
    def active(self) -> bool:
        return bool(self._rules)

    def matches(self, rel_posix: str, is_dir: bool = False) -> bool:
        if not self._rules:
            return False
        norm = rel_posix.strip("/")
        if not norm:
            return False
        ignored = False
        for rule in self._rules:
            if rule.match_path(norm, is_dir=is_dir):
                ignored = not rule.negated
        return ignored

    def matches_dir(self, rel_posix: str) -> bool:
        return self.matches(rel_posix, is_dir=True)

    def matches_file(self, rel_posix: str) -> bool:
        return self.matches(rel_posix, is_dir=False)


def _parse_dietignore_file(path: Path) -> list[_Rule]:
    rules: list[_Rule] = []
    try:
        text = path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return rules
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        rules.append(_Rule(line))
    return rules


def load_dietignore(target: Path, git_root: Path | None = None) -> DietIgnore:
    """Load .dietignore from git root and/or target directory if present."""
    base = target.parent if target.is_file() else target
    base = base.resolve()
    if git_root is None:
        git_root = find_git_root(base)

    paths: list[Path] = []
    if git_root is not None:
        g_ignore = git_root / ".dietignore"
        if g_ignore.is_file():
            paths.append(g_ignore)
    t_ignore = base / ".dietignore"
    if t_ignore.is_file() and t_ignore not in paths:
        paths.append(t_ignore)

    rules: list[_Rule] = []
    for p in paths:
        rules.extend(_parse_dietignore_file(p))
    return DietIgnore(rules)


def iter_repo_files(
    root: Path,
    ext_filter: set[str] | None = None,
    dietignore: DietIgnore | None = None,
) -> list[Path]:
    """Walk target path yielding deterministic sorted non-ignored source files."""
    if root.is_file():
        if is_ignored_file(root):
            return []
        if ext_filter and root.suffix.lower() not in ext_filter:
            return []
        if dietignore and dietignore.matches_file(root.name):
            return []
        return [root]

    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        base = Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if is_ignored_dir(d):
                continue
            if dietignore and dietignore.active:
                rel_dir = (base / d).relative_to(root).as_posix()
                if dietignore.matches_dir(rel_dir):
                    continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = base / fname
            if is_ignored_file(fpath):
                continue
            if ext_filter and fpath.suffix.lower() not in ext_filter:
                continue
            if dietignore and dietignore.active:
                rel_file = fpath.relative_to(root).as_posix()
                if dietignore.matches_file(rel_file):
                    continue
            files.append(fpath)
    return files
