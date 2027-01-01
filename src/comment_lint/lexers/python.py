"""Python comment extraction using the tokenize module."""

from __future__ import annotations

import io
import tokenize

from comment_lint.lexers.common import CommentSpan, line_offsets


def lex_python(source: str) -> list[CommentSpan]:
    offsets = line_offsets(source)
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
