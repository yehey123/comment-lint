"""Shared comment span type and span offset helpers for the lexers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommentSpan:
    """Exact source span of a single comment token."""

    line: int
    col: int
    start_offset: int
    end_offset: int
    text: str


def line_offsets(source: str) -> list[int]:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def lex_block_comment(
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


def lex_c_line_comment(
    source: str, start_i: int, line: int, col: int
) -> tuple[CommentSpan, int, int]:
    end_i = source.find("\n", start_i)
    end_i = len(source) if end_i == -1 else end_i
    span = CommentSpan(line, col, start_i, end_i, source[start_i:end_i])
    return span, end_i, col + (end_i - start_i)
