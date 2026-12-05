"""Enforce the file-size convention: ~150 lines per code file, 300 at most.

Usage: uv run python scripts/check_file_size.py [paths...]  (default: .)
Files over SOFT_LIMIT are reported as warnings; over HARD_LIMIT the run fails.
Only code counts: documentation (Markdown and the like), migrations, virtual
environments, dependencies and collected static files are ignored.
"""

from __future__ import annotations

from pathlib import Path
import sys

SOFT_LIMIT = 150
HARD_LIMIT = 300
SUFFIXES = {".py", ".sh", ".js", ".mjs", ".ts", ".tsx", ".css"}
SKIP_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    "migrations",
    "node_modules",
    "vendor",
    "staticfiles",
    "media",
}


def iter_files(roots: list[Path]) -> list[Path]:
    """Return the code files under ``roots`` that the convention covers."""
    files: list[Path] = []
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix in SUFFIXES:
                if not SKIP_PARTS.intersection(path.parts):
                    files.append(path)
    return files


def main(argv: list[str]) -> int:
    """Print oversize files; return 1 when any file exceeds the hard limit."""
    roots = [Path(arg) for arg in argv] or [Path(".")]
    failed = False
    for path in iter_files(roots):
        lines = sum(1 for _ in path.open(encoding="utf-8"))
        if lines > HARD_LIMIT:
            print(f"ERROR {path}: {lines} lines (max {HARD_LIMIT})")
            failed = True
        elif lines > SOFT_LIMIT:
            print(f"warn  {path}: {lines} lines (aim for {SOFT_LIMIT})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
