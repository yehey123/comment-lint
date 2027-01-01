"""C-family comment extraction for C-style languages with // and block comments."""

from __future__ import annotations

from comment_lint.lexers.common import CommentSpan, lex_block_comment, lex_c_line_comment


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


def lex_c_family(source: str) -> list[CommentSpan]:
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
            span, i, col = lex_c_line_comment(source, i, line, col)
            spans.append(span)
        elif ch == "/" and nxt == "*":
            span, i, line, col = lex_block_comment(source, i, line, col)
            spans.append(span)
        else:
            line, col = (line + 1, 1) if ch == "\n" else (line, col + 1)
            i += 1

    return spans
