"""Hash-style comment extraction for shell, YAML, TOML, and Dockerfile-like files."""

from __future__ import annotations

from comment_lint.lexers.common import CommentSpan, line_offsets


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


def lex_hash(source: str) -> list[CommentSpan]:
    spans: list[CommentSpan] = []
    offsets = line_offsets(source)
    for line_no, raw_line in enumerate(source.splitlines(), start=1):
        span = _lex_hash_line(raw_line, line_no, offsets[line_no - 1])
        if span is not None:
            spans.append(span)
    return spans
