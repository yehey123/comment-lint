"""SQL comment extraction with single-quote string handling."""

from __future__ import annotations

from comment_lint.lexers.common import CommentSpan, lex_block_comment, lex_c_line_comment


def _advance_sql_quote(source: str, i: int, line: int, col: int) -> tuple[int, int, int, bool]:
    ch = source[i]
    nxt = source[i + 1] if i + 1 < len(source) else ""
    if ch == "'" and nxt == "'":
        return i + 2, line, col + 2, True
    in_quote = ch != "'"
    if ch == "\n":
        return i + 1, line + 1, 1, in_quote
    return i + 1, line, col + 1, in_quote


def lex_sql(source: str) -> list[CommentSpan]:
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
            span, i, col = lex_c_line_comment(source, i, line, col)
            spans.append(span)
        elif ch == "/" and nxt == "*":
            span, i, line, col = lex_block_comment(source, i, line, col)
            spans.append(span)
        else:
            line, col = (line + 1, 1) if ch == "\n" else (line, col + 1)
            i += 1
    return spans
