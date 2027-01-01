"""Source file discovery for comment-lint: walks targets and skips excluded and generated files."""

from __future__ import annotations

from pathlib import Path

from comment_lint.lexers import is_supported_file

_EXCLUDE = frozenset(
    {
        ".git",
        ".claude",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        ".astro",
        "out",
        "dist",
        "build",
        "vendor",
        ".dart_tool",
        "public",
    }
)
GENERATED_FILES = frozenset({"next-env.d.ts"})


def _collect_from_target(target: Path, found: set[Path]) -> None:
    resolved = target.resolve()
    if not resolved.exists():
        return
    if resolved.is_file():
        if is_supported_file(resolved) and resolved.name not in GENERATED_FILES:
            found.add(resolved)
        return
    if resolved.is_dir():
        for p in resolved.rglob("*"):
            if (
                p.is_file()
                and not (set(p.parts) & _EXCLUDE)
                and p.name not in GENERATED_FILES
                and is_supported_file(p)
            ):
                found.add(p.resolve())


def collect_files(targets: list[Path]) -> list[Path]:
    """Recursively gather supported source files under *targets*."""
    found: set[Path] = set()
    for t in targets:
        _collect_from_target(t, found)
    return sorted(found)
