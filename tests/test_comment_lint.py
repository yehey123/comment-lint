"""Tests for comment-lint lexers, rules, stripper, and Claude/agy hook protocols."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from comment_lint.cli import main
from comment_lint.rules import Policy, check_file, strip_comments


def test_python_directives_preserved_and_comments_classified(tmp_path: Path) -> None:
    p = tmp_path / "app.py"
    p.write_text(
        "#!/usr/bin/env python3\n"
        "# -*- coding: utf-8 -*-\n"
        'url = "https://example.com/#not-a-comment"\n'
        "x = 1  # simple comment\n"
        "y = 2  # intentionally skipping lock for simplicity\n"
        "z = 3  # noqa: E501\n",
        encoding="utf-8",
    )
    findings = check_file(p)
    assert [(f.line, f.rule) for f in findings] == [
        (4, "CMT001"),
        (5, "CMT002"),
        (6, "CMT003"),
    ]


def test_python_strip_preserves_strings_and_shebang(tmp_path: Path) -> None:
    p = tmp_path / "app.py"
    src = (
        "#!/usr/bin/env python3\n"
        "# standalone excuse comment\n"
        'url = "https://example.com/#anchor"\n'
        "x = 1  # trailing comment\n"
    )
    cleaned = strip_comments(p, src)
    assert cleaned == '#!/usr/bin/env python3\nurl = "https://example.com/#anchor"\nx = 1\n'


def test_ts_go_sql_dockerfile_lexers(tmp_path: Path) -> None:
    ts = tmp_path / "app.ts"
    ts_src = (
        'const url = "https://api.example.com//v1";\n'
        "// workaround for now\n"
        "const a = 1; /* block comment */\n"
    )
    ts.write_text(ts_src, encoding="utf-8")
    assert [f.rule for f in check_file(ts)] == ["CMT002", "CMT001"]
    assert "https://api.example.com//v1" in strip_comments(ts, ts_src)
    assert "workaround" not in strip_comments(ts, ts_src)

    go_f = tmp_path / "main.go"
    go_f.write_text(
        "//go:embed assets/*\npackage main\n// safe because single worker\n", encoding="utf-8"
    )
    assert [f.rule for f in check_file(go_f)] == ["CMT002"]

    dkr = tmp_path / "Dockerfile"
    dkr.write_text(
        "# syntax=docker/dockerfile:1\n# hack for build\nFROM python:3.12\n", encoding="utf-8"
    )
    assert [f.rule for f in check_file(dkr)] == ["CMT002"]

    sql = tmp_path / "001.sql"
    sql.write_text("SELECT '-- not a comment'; -- real comment\n", encoding="utf-8")
    assert [f.rule for f in check_file(sql)] == ["CMT001"]
    assert "'-- not a comment'" in strip_comments(sql, sql.read_text(encoding="utf-8"))


def test_rationalizations_only_mode(tmp_path: Path) -> None:
    p = tmp_path / "a.py"
    p.write_text("x = 1  # neutral note\ny = 2  # workaround for now\n", encoding="utf-8")
    findings = check_file(p, Policy(ban_all_comments=False))
    assert [f.rule for f in findings] == ["CMT002"]


def test_claude_and_agy_hooks(tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    p = tmp_path / "bad.py"
    p.write_text("x = 1  # intentionally bypassed\n", encoding="utf-8")

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"tool_input": {"file_path": str(p)}})))
    assert main(["hook", "--target", "auto"]) == 2
    assert "CMT002" in capsys.readouterr().err

    agy_payload = {
        "hookEventName": "PostToolUse",
        "toolCall": {"name": "edit_file", "args": {"Path": str(p)}},
        "error": "",
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(agy_payload)))
    assert main(["hook", "--target", "auto"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "CMT002" in out["overwriteResult"]


def test_ts_triple_slash_reference_directives_are_kept(tmp_path: Path) -> None:
    src = (
        '/// <reference types="node" />\n'
        '/// <reference path="./types.d.ts" />\n'
        '/// <reference lib="es2020" />\n'
        '/// <reference no-default-lib="true" />\n'
        "export const a = 1;\n"
    )
    for name in ("env.ts", "env.tsx"):
        p = tmp_path / name
        p.write_text(src, encoding="utf-8")
        assert check_file(p) == []
        assert strip_comments(p, src) == src


def test_ts_triple_slash_invalid_forms_are_errors(tmp_path: Path) -> None:
    p = tmp_path / "env.ts"
    src = (
        "/// normal text\n"
        '/// <reference types="node" /> trailing words\n'
        'export const a = "/// <reference types=\\"node\\" />";\n'
    )
    p.write_text(src, encoding="utf-8")
    assert [(f.line, f.rule) for f in check_file(p)] == [(1, "CMT001"), (2, "CMT001")]
    assert strip_comments(p, src) == 'export const a = "/// <reference types=\\"node\\" />";\n'


def test_js_jsdoc_type_hints_are_kept(tmp_path: Path) -> None:
    src = (
        "/** @type {import('next').NextConfig} */\n"
        "export default {};\n"
        "/**\n * @type {import('next').NextConfig}\n */\n"
        "const cfg = {};\n"
    )
    for name in ("next.config.js", "app.jsx", "next.config.mjs", "next.config.cjs"):
        p = tmp_path / name
        p.write_text(src, encoding="utf-8")
        assert check_file(p) == []
        assert strip_comments(p, src) == src


def test_js_jsdoc_other_text_and_ts_hints_are_errors(tmp_path: Path) -> None:
    js = tmp_path / "app.js"
    js_src = (
        "/** @type {X} some reason */\n"
        "/** @param {string} a */\n"
        "// @type {X}\n"
        "/** @type {X} @param {Y} b */\n"
    )
    js.write_text(js_src, encoding="utf-8")
    assert [(f.line, f.rule) for f in check_file(js)] == [
        (1, "CMT001"),
        (2, "CMT001"),
        (3, "CMT001"),
        (4, "CMT001"),
    ]

    for name in ("app.ts", "app.tsx"):
        ts = tmp_path / name
        ts.write_text("/** @type {X} */\nconst a = 1;\n", encoding="utf-8")
        assert [f.rule for f in check_file(ts)] == ["CMT001"]
        assert "@type" not in strip_comments(ts, ts.read_text(encoding="utf-8"))


def test_generated_next_env_is_skipped_everywhere(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    env = tmp_path / "next-env.d.ts"
    src = '// NOTE: generated\n/// <reference types="next" />\n'
    env.write_text(src, encoding="utf-8")

    assert main(["check", str(tmp_path), "--root", str(tmp_path)]) == 0
    assert main(["check", str(env), "--root", str(tmp_path)]) == 0

    payload = {"tool_input": {"file_path": str(env)}}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert main(["hook", "--target", "auto"]) == 0
    assert capsys.readouterr().err == ""

    assert main(["strip", str(env), "--root", str(tmp_path)]) == 0
    assert env.read_text(encoding="utf-8") == src
    assert main(["strip", str(tmp_path), "--root", str(tmp_path)]) == 0
    assert env.read_text(encoding="utf-8") == src


def test_astro_dir_excluded(tmp_path: Path) -> None:
    astro_dir = tmp_path / ".astro"
    astro_dir.mkdir()
    (astro_dir / "types.d.ts").write_text(
        '/// <reference types="astro/client" />\n', encoding="utf-8"
    )
    (tmp_path / "clean.ts").write_text("export const x = 1;\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 0
