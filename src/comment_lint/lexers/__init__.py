"""Comment lexers grouped by language family, with file-type dispatch."""

from comment_lint.lexers.common import CommentSpan
from comment_lint.lexers.dispatch import extract_comments, is_mandatory_directive, is_supported_file

__all__ = ["CommentSpan", "extract_comments", "is_mandatory_directive", "is_supported_file"]
