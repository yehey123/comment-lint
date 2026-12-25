"""Comment classification rules (CMT001–CMT003) and safe lexer-backed stripping."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from comment_lint.lexers import CommentSpan, extract_comments, is_mandatory_directive

_SUPPRESSION_RE = re.compile(
    r"\b(?:"
    r"noqa|type:\s*ignore|pylint:\s*disable|mypy:|pyright:|"
    r"eslint-disable|@ts-ignore|@ts-nocheck|@ts-expect-error|"
    r"nolint|shellcheck\s+disable|hadolint\s+ignore|"
    r"ignore_for_file|ignore:|"
    r"py-lint:\s*ignore|deploy-lint:\s*ignore|ts-lint:\s*ignore|"
    r"go-lint:\s*ignore|flutter-lint:\s*ignore"
    r")\b",
    re.IGNORECASE,
)

_RATIONALIZATION_RE = re.compile(
    r"\b(?:"
    r"intentionally|deliberately|for\s+simplicity|for\s+now|"
    r"safe\s+because|acceptable\s+because|good\s+enough|"
    r"no\s+need\s+to|we\s+don't\s+need|not\s+needed\s+here|"
    r"backwards?\s+compatib|trade-?off|workaround|shortcut|"
    r"single[- ]instance|single[- ]worker|assumed\s+to\s+be|"
    r"guaranteed\s+to|todo|fixme|hack|xxx"
    r")\b",
    re.IGNORECASE,
)


class Severity(StrEnum):
    """Severity level for comment-lint findings."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    """A single comment-lint finding."""

    rule: str
    severity: Severity
    path: Path
    line: int
    col: int
    message: str


@dataclass(frozen=True)
class Policy:
    """Configurable comment-lint policy."""

    ban_all_comments: bool = True
    ban_suppressions: bool = True
    allow_prefixes: tuple[str, ...] = ()


def _is_allowed_prefix(text: str, allow_prefixes: tuple[str, ...]) -> bool:
    stripped = text.strip()
    return any(stripped.startswith(prefix) for prefix in allow_prefixes)


def classify_comment(path: Path, span: CommentSpan, policy: Policy) -> Finding | None:
    """Classify a single comment span into CMT003, CMT002, CMT001, or None."""
    if is_mandatory_directive(path, span) or _is_allowed_prefix(span.text, policy.allow_prefixes):
        return None

    preview = span.text.strip().splitlines()[0][:72]
    if policy.ban_suppressions and _SUPPRESSION_RE.search(span.text):
        return Finding(
            rule="CMT003",
            severity=Severity.ERROR,
            path=path,
            line=span.line,
            col=span.col,
            message=f"Linter/type suppression comment forbidden: `{preview}`",
        )
    if _RATIONALIZATION_RE.search(span.text):
        return Finding(
            rule="CMT002",
            severity=Severity.ERROR,
            path=path,
            line=span.line,
            col=span.col,
            message=f"AI rationalization/deferral comment forbidden: `{preview}`",
        )
    if policy.ban_all_comments:
        return Finding(
            rule="CMT001",
            severity=Severity.ERROR,
            path=path,
            line=span.line,
            col=span.col,
            message=f"Comment forbidden (make code self-documenting): `{preview}`",
        )
    return None


def check_file(path: Path, policy: Policy | None = None) -> list[Finding]:
    """Run comment-lint rules on *path*."""
    active_policy = policy or Policy()
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return []
    findings: list[Finding] = []
    for span in extract_comments(path, source):
        hit = classify_comment(path, span, active_policy)
        if hit is not None:
            findings.append(hit)
    return findings


def strip_comments(path: Path, source: str, policy: Policy | None = None) -> str:
    """Remove all non-directive, non-allowlisted comments from *source* safely."""
    active_policy = policy or Policy()
    spans = [
        s
        for s in extract_comments(path, source)
        if not is_mandatory_directive(path, s)
        and not _is_allowed_prefix(s.text, active_policy.allow_prefixes)
    ]
    if not spans:
        return source

    pieces: list[str] = []
    cursor = 0
    for span in spans:
        line_start = source.rfind("\n", 0, span.start_offset) + 1
        before_on_line = source[line_start : span.start_offset]
        end = span.end_offset
        if before_on_line.strip() == "":
            # Comment-only line: drop entire line including trailing newline if present
            if end < len(source) and source[end] == "\n":
                end += 1
            pieces.append(source[cursor:line_start])
        else:
            # Inline trailing comment: strip preceding spaces on the same line
            trimmed_start = span.start_offset
            while trimmed_start > line_start and source[trimmed_start - 1] in {" ", "\t"}:
                trimmed_start -= 1
            pieces.append(source[cursor:trimmed_start])
        cursor = end
    pieces.append(source[cursor:])
    cleaned = "".join(pieces)
    # Collapse 3+ consecutive blank lines introduced by stripped comment blocks
    return re.sub(r"\n{3,}", "\n\n", cleaned)
