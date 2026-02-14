"""Repository exploration tools for tracer agents."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


# Directories to always skip during traversal
_SKIP_DIRS = {
    "node_modules",
    ".git",
    "build",
    "dist",
    "__pycache__",
    ".next",
    ".nuxt",
    ".cache",
    "venv",
    ".venv",
    "env",
}

# File extensions to always skip (binary / non-source assets)
_SKIP_EXTENSIONS = {
    # Images
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    # Fonts
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    # Video / audio
    ".mp4", ".mp3", ".avi", ".mov", ".webm", ".ogg", ".wav",
    # Archives
    ".zip", ".tar", ".gz", ".rar", ".7z",
    # Compiled / binary
    ".pyc", ".pyo", ".so", ".dll", ".exe", ".o", ".a",
    # Maps
    ".map",
}


class RepoTools:
    """Filesystem exploration utilities scoped to a repository root."""

    def __init__(self, repo_root: str) -> None:
        self.repo_root = Path(repo_root).resolve()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def grep(
        self,
        pattern: str,
        glob: str = "**/*",
        max_results: int = 50,
    ) -> list[dict[str, Any]]:
        """Regex search across files matching *glob*.

        Returns a list of dicts with keys:
            file  (str)  — path relative to repo root
            line_number (int)
            line_content (str)
            match (str) — the matched substring
        """
        try:
            regex = re.compile(pattern)
        except re.error:
            return []

        results: list[dict[str, Any]] = []

        for filepath in sorted(self.repo_root.glob(glob)):
            if not filepath.is_file():
                continue
            if self._should_skip(filepath):
                continue

            try:
                text = filepath.read_text(encoding="utf-8", errors="ignore")
            except (OSError, PermissionError):
                continue

            for line_number, line in enumerate(text.splitlines(), start=1):
                m = regex.search(line)
                if m:
                    results.append(
                        {
                            "file": str(filepath.relative_to(self.repo_root)),
                            "line_number": line_number,
                            "line_content": line,
                            "match": m.group(0),
                        }
                    )
                    if len(results) >= max_results:
                        return results

        return results

    def read_file(
        self,
        relative_path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> str:
        """Read file content, optionally limited to a line range.

        Returns numbered lines like ``  2| content``.
        """
        filepath = (self.repo_root / relative_path).resolve()

        # Safety: stay within repo root
        if not filepath.is_relative_to(self.repo_root):
            return "ERROR: path escapes repository root"

        if not filepath.is_file():
            return f"ERROR: file not found: {relative_path}"

        try:
            text = filepath.read_text(encoding="utf-8", errors="ignore")
        except (OSError, PermissionError) as exc:
            return f"ERROR: {exc}"

        lines = text.splitlines()
        start = (start_line or 1) - 1  # convert to 0-based
        end = end_line or len(lines)

        numbered = []
        for idx in range(max(start, 0), min(end, len(lines))):
            numbered.append(f"{idx + 1:>4}| {lines[idx]}")

        return "\n".join(numbered)

    def list_directory(self, relative_path: str = "") -> list[dict[str, Any]]:
        """List directory entries.

        Returns list of dicts with name, type ('file' | 'directory'), size.
        """
        dirpath = (self.repo_root / relative_path).resolve()

        if not dirpath.is_relative_to(self.repo_root):
            return []
        if not dirpath.is_dir():
            return []

        entries: list[dict[str, Any]] = []
        try:
            for item in sorted(dirpath.iterdir()):
                if item.name in _SKIP_DIRS:
                    continue
                entry: dict[str, Any] = {"name": item.name}
                if item.is_dir():
                    entry["type"] = "directory"
                    entry["size"] = 0
                else:
                    entry["type"] = "file"
                    try:
                        entry["size"] = item.stat().st_size
                    except OSError:
                        entry["size"] = 0
                entries.append(entry)
        except (OSError, PermissionError):
            pass

        return entries

    def get_file_tree(self, max_depth: int = 4) -> str:
        """Return an ASCII tree representation of the repository."""
        lines: list[str] = [self.repo_root.name + "/"]
        self._walk_tree(self.repo_root, "", max_depth, 0, lines)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _should_skip(self, path: Path) -> bool:
        """Return True if *path* should be excluded from search/traversal."""
        # Skip known directories anywhere in the path
        for part in path.parts:
            if part in _SKIP_DIRS:
                return True

        # Skip binary / asset file extensions
        if path.suffix.lower() in _SKIP_EXTENSIONS:
            return True

        return False

    def _walk_tree(
        self,
        directory: Path,
        prefix: str,
        max_depth: int,
        current_depth: int,
        lines: list[str],
    ) -> None:
        """Recursively build tree lines."""
        if current_depth >= max_depth:
            return

        try:
            entries = sorted(directory.iterdir(), key=lambda p: (p.is_file(), p.name))
        except (OSError, PermissionError):
            return

        # Filter
        entries = [
            e for e in entries
            if e.name not in _SKIP_DIRS and not (e.is_file() and e.suffix.lower() in _SKIP_EXTENSIONS)
        ]

        for i, entry in enumerate(entries):
            is_last = i == len(entries) - 1
            connector = "`-- " if is_last else "|-- "
            lines.append(f"{prefix}{connector}{entry.name}")

            if entry.is_dir():
                extension = "    " if is_last else "|   "
                self._walk_tree(
                    entry, prefix + extension, max_depth, current_depth + 1, lines
                )
