"""File-type detection, mandatory directive detection, and comment extraction dispatch."""

from __future__ import annotations

import re
from pathlib import Path

from comment_lint.lexers.c_family import lex_c_family
from comment_lint.lexers.common import CommentSpan
from comment_lint.lexers.hash_style import lex_hash
from comment_lint.lexers.python import lex_python
from comment_lint.lexers.sql import lex_sql

_PY_EXTS = frozenset({".py", ".pyi"})
_C_EXTS = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".dart", ".java", ".rs"})
_HASH_EXTS = frozenset({".sh", ".bash", ".zsh", ".yml", ".yaml", ".toml", ".conf"})
_SQL_EXTS = frozenset({".sql"})
_TS_EXTS = frozenset({".ts", ".tsx"})
_JS_TYPE_HINT_EXTS = frozenset({".js", ".jsx", ".mjs", ".cjs"})

_PY_ENCODING_RE = re.compile(r"^#\s*-\*-\s*coding[:=]\s*[-\w.]+\s*-\*-|^#\s*coding[:=]\s*[-\w.]+")
_DOCKER_DIRECTIVE_RE = re.compile(r"^#\s*(?:syntax|escape)\s*=", re.IGNORECASE)
_GO_DIRECTIVE_RE = re.compile(r"^//(?:go:[a-z]+|\s*\+build\b)")
_TS_REFERENCE_RE = re.compile(r'/// <reference (?:path|types|lib|no-default-lib)="[^"]*" />')
_JSDOC_TYPE_RE = re.compile(r"/\*\*\s*(?:\*\s*)?@type\s*\{(?:[^{}]|\{[^{}]*\})*\}\s*\*/")


def is_supported_file(path: Path) -> bool:
    """Return True if *path* has a supported comment grammar."""
    name = path.name.lower()
    suffix = path.suffix.lower()
    posix = path.as_posix().lower()
    return (
        suffix in _PY_EXTS
        or suffix in _C_EXTS
        or suffix in _HASH_EXTS
        or suffix in _SQL_EXTS
        or name == "dockerfile"
        or name.startswith("dockerfile.")
        or name.endswith(".dockerfile")
        or "/.githooks/" in posix
    )


def is_mandatory_directive(path: Path, span: CommentSpan) -> bool:
    """Return True if *span* is a machine/compiler directive that must never be stripped."""
    text = span.text.strip()
    if span.line == 1 and text.startswith("#!"):
        return True
    if span.line <= 2 and path.suffix.lower() in _PY_EXTS and _PY_ENCODING_RE.match(text):
        return True
    suffix = path.suffix.lower()
    if suffix in _TS_EXTS and _TS_REFERENCE_RE.fullmatch(text):
        return True
    if suffix in _JS_TYPE_HINT_EXTS and _JSDOC_TYPE_RE.fullmatch(text):
        return True
    name = path.name.lower()
    if (
        span.line <= 2
        and (name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile"))
        and _DOCKER_DIRECTIVE_RE.match(text)
    ):
        return True
    return path.suffix.lower() == ".go" and bool(_GO_DIRECTIVE_RE.match(text))


def extract_comments(path: Path, source: str) -> list[CommentSpan]:
    """Extract all comment spans from *source* using the appropriate lexer."""
    suffix = path.suffix.lower()
    if suffix in _PY_EXTS:
        return lex_python(source)
    if suffix in _C_EXTS:
        return lex_c_family(source)
    if suffix in _SQL_EXTS:
        return lex_sql(source)
    return lex_hash(source)
