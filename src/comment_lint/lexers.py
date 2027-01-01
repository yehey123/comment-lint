"""Lexer-backed comment extraction for Python, C-family, hash-style, and SQL files."""

from __future__ import annotations

import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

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


@dataclass(frozen=True)
class CommentSpan:
    """Exact source span of a single comment token."""

    line: int
    col: int
    start_offset: int
    end_offset: int
    text: str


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


def _line_offsets(source: str) -> list[int]:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def _lex_python(source: str) -> list[CommentSpan]:
    offsets = _line_offsets(source)
    spans: list[CommentSpan] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type != tokenize.COMMENT:
                continue
            s_line, s_col = tok.start
            e_line, e_col = tok.end
            start_off = offsets[s_line - 1] + s_col
            end_off = offsets[e_line - 1] + e_col
            spans.append(
                CommentSpan(
                    line=s_line,
                    col=s_col + 1,
                    start_offset=start_off,
                    end_offset=end_off,
                    text=tok.string,
                )
            )
    except tokenize.TokenError:
        return spans
    return spans


def _lex_block_comment(
    source: str, start_i: int, start_line: int, start_col: int
) -> tuple[CommentSpan, int, int, int]:
    end_pos = source.find("*/", start_i + 2)
    end_i = len(source) if end_pos == -1 else end_pos + 2
    chunk = source[start_i:end_i]
    span = CommentSpan(
        line=start_line,
        col=start_col,
        start_offset=start_i,
        end_offset=end_i,
        text=chunk,
    )
    newlines = chunk.count("\n")
    if newlines:
        return span, end_i, start_line + newlines, len(chunk) - chunk.rfind("\n")
    return span, end_i, start_line, start_col + len(chunk)


def _advance_in_quote(
    source: str, i: int, line: int, col: int, in_quote: str
) -> tuple[int, int, int, str | None]:
    ch = source[i]
    if ch == "\\" and in_quote != "`" and i + 1 < len(source):
        return i + 2, line, col + 2, in_quote
    next_quote = None if ch == in_quote else in_quote
    if ch == "\n":
        return i + 1, line + 1, 1, next_quote
    return i + 1, line, col + 1, next_quote


def _lex_c_line_comment(
    source: str, start_i: int, line: int, col: int
) -> tuple[CommentSpan, int, int]:
    end_i = source.find("\n", start_i)
    end_i = len(source) if end_i == -1 else end_i
    span = CommentSpan(line, col, start_i, end_i, source[start_i:end_i])
    return span, end_i, col + (end_i - start_i)


def _lex_c_family(source: str) -> list[CommentSpan]:
    spans: list[CommentSpan] = []
    n = len(source)
    i, line, col = 0, 1, 1
    in_quote: str | None = None

    while i < n:
        if in_quote is not None:
            i, line, col, in_quote = _advance_in_quote(source, i, line, col, in_quote)
            continue

        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if ch in {"'", '"', "`"}:
            in_quote = ch
            i, col = i + 1, col + 1
        elif ch == "/" and nxt == "/":
            span, i, col = _lex_c_line_comment(source, i, line, col)
            spans.append(span)
        elif ch == "/" and nxt == "*":
            span, i, line, col = _lex_block_comment(source, i, line, col)
            spans.append(span)
        else:
            line, col = (line + 1, 1) if ch == "\n" else (line, col + 1)
            i += 1

    return spans


def _lex_hash_line(raw_line: str, line_no: int, line_start_off: int) -> CommentSpan | None:
    in_quote: str | None = None
    i = 0
    while i < len(raw_line):
        ch = raw_line[i]
        if in_quote is not None:
            if ch == "\\" and in_quote == '"' and i + 1 < len(raw_line):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in {"'", '"'}:
            in_quote = ch
        elif ch == "#" and (i == 0 or raw_line[i - 1].isspace() or raw_line[i - 1] in ";)"):
            return CommentSpan(
                line=line_no,
                col=i + 1,
                start_offset=line_start_off + i,
                end_offset=line_start_off + len(raw_line),
                text=raw_line[i:],
            )
        i += 1
    return None


def _lex_hash(source: str) -> list[CommentSpan]:
    spans: list[CommentSpan] = []
    offsets = _line_offsets(source)
    for line_no, raw_line in enumerate(source.splitlines(), start=1):
        span = _lex_hash_line(raw_line, line_no, offsets[line_no - 1])
        if span is not None:
            spans.append(span)
    return spans


def _advance_sql_quote(source: str, i: int, line: int, col: int) -> tuple[int, int, int, bool]:
    ch = source[i]
    nxt = source[i + 1] if i + 1 < len(source) else ""
    if ch == "'" and nxt == "'":
        return i + 2, line, col + 2, True
    in_quote = ch != "'"
    if ch == "\n":
        return i + 1, line + 1, 1, in_quote
    return i + 1, line, col + 1, in_quote


def _lex_sql(source: str) -> list[CommentSpan]:
    spans: list[CommentSpan] = []
    n = len(source)
    i, line, col = 0, 1, 1
    in_quote = False

    while i < n:
        if in_quote:
            i, line, col, in_quote = _advance_sql_quote(source, i, line, col)
            continue
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "'":
            in_quote = True
            i, col = i + 1, col + 1
        elif ch == "-" and nxt == "-":
            span, i, col = _lex_c_line_comment(source, i, line, col)
            spans.append(span)
        elif ch == "/" and nxt == "*":
            span, i, line, col = _lex_block_comment(source, i, line, col)
            spans.append(span)
        else:
            line, col = (line + 1, 1) if ch == "\n" else (line, col + 1)
            i += 1
    return spans


def extract_comments(path: Path, source: str) -> list[CommentSpan]:
    """Extract all comment spans from *source* using the appropriate lexer."""
    suffix = path.suffix.lower()
    if suffix in _PY_EXTS:
        return _lex_python(source)
    if suffix in _C_EXTS:
        return _lex_c_family(source)
    if suffix in _SQL_EXTS:
        return _lex_sql(source)
    return _lex_hash(source)
