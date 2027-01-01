"""CLI, diff filter, reporters, stripper, and Claude/agy PostToolUse hook for comment-lint."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Any

from comment_lint.diff import changed_lines_from_git
from comment_lint.files import GENERATED_FILES, collect_files
from comment_lint.lexers import is_supported_file
from comment_lint.rules import Finding, Policy, Severity, check_file, strip_comments


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _format_findings(findings: list[Finding], root: Path, fmt: str) -> str:
    if fmt == "github":
        rows: list[str] = []
        for f in findings:
            lvl = "error" if f.severity == Severity.ERROR else "warning"
            msg = f.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            rows.append(
                f"::{lvl} file={_rel(f.path, root)},line={f.line},col={f.col},title={f.rule}::{msg}"
            )
        return "\n".join(rows)
    lines = [
        f"{_rel(f.path, root)}:{f.line}:{f.col} "
        f"[{'ERROR' if f.severity == Severity.ERROR else 'WARN'}] {f.rule} {f.message}"
        for f in findings
    ]
    n_err = sum(1 for f in findings if f.severity == Severity.ERROR)
    n_warn = sum(1 for f in findings if f.severity == Severity.WARNING)
    lines.append(f"comment-lint: {n_err} errors, {n_warn} warnings")
    return "\n".join(lines)


def _make_policy(args: argparse.Namespace) -> Policy:
    return Policy(
        ban_all_comments=not args.rationalizations_only,
        ban_suppressions=not args.allow_suppressions,
        allow_prefixes=tuple(args.allow_prefix),
    )


def _run_check(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    raw_paths = [Path(p) for p in args.paths] if args.paths else [root]
    targets = [p if p.is_absolute() else (root / p) for p in raw_paths]
    files = collect_files(targets)

    changed: dict[Path, set[int]] = {}
    if args.diff_ref:
        try:
            changed = changed_lines_from_git(root, args.diff_ref)
        except RuntimeError as exc:
            print(f"comment-lint git diff error: {exc}", file=sys.stderr)
            return 2
        files = [f for f in files if f in changed]

    policy = _make_policy(args)
    findings: list[Finding] = []
    for f in files:
        findings.extend(check_file(f, policy))
    if args.diff_ref:
        findings = [f for f in findings if f.line in changed.get(f.path.resolve(), set())]

    findings.sort(key=lambda x: (str(x.path), x.line, x.col, x.rule))
    out = _format_findings(findings, root, args.fmt)
    if out:
        print(out)
    return 1 if findings else 0


def _run_strip(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    raw_paths = [Path(p) for p in args.paths] if args.paths else [root]
    targets = [p if p.is_absolute() else (root / p) for p in raw_paths]
    files = collect_files(targets)
    policy = _make_policy(args)
    modified = 0

    for f in files:
        original = f.read_text(encoding="utf-8")
        cleaned = strip_comments(f, original, policy)
        if cleaned == original:
            continue
        modified += 1
        if args.dry_run:
            diff = difflib.unified_diff(
                original.splitlines(keepends=True),
                cleaned.splitlines(keepends=True),
                fromfile=_rel(f, root),
                tofile=_rel(f, root),
            )
            sys.stdout.writelines(diff)
        else:
            f.write_text(cleaned, encoding="utf-8")
            print(f"stripped: {_rel(f, root)}")

    action = "would modify" if args.dry_run else "stripped"
    print(f"comment-lint: {action} {modified} file(s)")
    return 0


def _extract_hook_path(payload: dict[str, Any], target: str) -> Path | None:
    if target == "agy":
        tool_args = payload.get("toolCall", {}).get("args", {})
        raw_path = (
            str(tool_args.get("Path") or tool_args.get("path") or tool_args.get("file_path") or "")
            if isinstance(tool_args, dict)
            else ""
        )
    else:
        tool_input = payload.get("tool_input", {})
        raw_path = str(tool_input.get("file_path", "")) if isinstance(tool_input, dict) else ""
    return Path(raw_path) if raw_path else None


def _run_hook(args: argparse.Namespace) -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"comment-lint hook invalid JSON: {exc}", file=sys.stderr)
        return 2

    target = (
        ("agy" if "toolCall" in payload else "claude") if args.target == "auto" else args.target
    )
    if target == "agy" and payload.get("error"):
        print("{}")
        return 0

    file_path = _extract_hook_path(payload, target)
    findings = (
        check_file(file_path.resolve(), _make_policy(args))
        if file_path is not None
        and file_path.is_file()
        and is_supported_file(file_path)
        and file_path.name not in GENERATED_FILES
        else []
    )
    if not findings or file_path is None:
        if target == "agy":
            print("{}")
        return 0

    lines = [f"{file_path.name}:{f.line}:{f.col} [ERROR] {f.rule} {f.message}" for f in findings]
    if len(lines) > 30:
        lines = [*lines[:30], f"... ({len(lines) - 30} more comments truncated)"]
    msg = (
        "comment-lint violations (remove comments — do not justify rule breaks in comments):\n"
        + "\n".join(lines)
    )
    if target == "agy":
        print(json.dumps({"overwriteResult": msg}))
        return 0
    print(msg, file=sys.stderr)
    return 2


def _add_policy_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--rationalizations-only",
        action="store_true",
        help="Only flag CMT002/CMT003 (AI justifications & suppressions), allow neutral comments.",
    )
    p.add_argument(
        "--allow-suppressions",
        action="store_true",
        help="Do not flag linter suppression comments (CMT003).",
    )
    p.add_argument(
        "--allow-prefix",
        action="append",
        default=[],
        help="Comment prefix to allow (repeatable).",
    )


def main(argv: list[str] | None = None) -> int:
    """CLI main."""
    parser = argparse.ArgumentParser(prog="comment-lint")
    sub = parser.add_subparsers(dest="cmd", required=True)

    chk = sub.add_parser("check", help="Fail when comments are present.")
    chk.add_argument("paths", nargs="*")
    chk.add_argument("--root", type=Path, default=Path.cwd())
    chk.add_argument("--diff", dest="diff_ref", default=None)
    chk.add_argument("--format", dest="fmt", choices=("text", "github"), default="text")
    _add_policy_flags(chk)

    stp = sub.add_parser("strip", help="Safely remove comments using language lexers.")
    stp.add_argument("paths", nargs="*")
    stp.add_argument("--root", type=Path, default=Path.cwd())
    stp.add_argument("--dry-run", action="store_true")
    _add_policy_flags(stp)

    hk = sub.add_parser("hook", help="Claude/agy PostToolUse hook.")
    hk.add_argument("--target", choices=("auto", "claude", "agy"), default="auto")
    _add_policy_flags(hk)

    args = parser.parse_args(argv)
    if args.cmd == "check":
        return _run_check(args)
    if args.cmd == "strip":
        return _run_strip(args)
    return _run_hook(args)


if __name__ == "__main__":
    raise SystemExit(main())
