# comment-lint

Language-agnostic comment linter and safe lexer-backed stripper (`Python`, `TS/JS`, `Go`, `Dart`, `Shell`, `Dockerfile`, `YAML`, `Nginx`, `SQL`) designed to stop AI agents from using comments to rationalize skipping rules or leaving stale excuses.

## Rules (All Errors by Default)
- **`CMT001`** — Inline comment present (make code self-documenting). Preserves mandatory machine directives (`#!`, `# -*- coding:`, `# syntax=`, `//go:*`, `/// <reference path|types|lib|no-default-lib="..." />` in `.ts`/`.tsx`, and a JSDoc comment holding only `@type {...}` in `.js`/`.jsx`/`.mjs`/`.cjs`).
- `next-env.d.ts` is skipped entirely, because Next.js regenerates it on every build.
- **`CMT002`** — AI rationalization / deferral comment (`intentionally`, `for simplicity`, `for now`, `safe because`, `workaround`, `trade-off`, `single-instance`, `TODO`, `FIXME`, `HACK`).
- **`CMT003`** — Linter/typechecker suppression comment (`noqa`, `type: ignore`, `eslint-disable`, `@ts-ignore`, `nolint`, `shellcheck disable`, `py-lint: ignore`, etc.).

## Usage
```bash
comment-lint check src/ --diff origin/main --format github
comment-lint strip src/ --dry-run   # preview lexer-safe comment removal
comment-lint strip src/             # remove all non-directive comments
```
