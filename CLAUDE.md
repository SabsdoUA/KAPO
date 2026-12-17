# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Claude Code specifics

- Preview: `.claude/launch.json` defines `frontend-source` (Vite `test:serve` on
  http://127.0.0.1:5173, source with HMR, `/api` proxied to :8080). Start it with the preview
  tool by that name. Auth, account changes, selling, uploads and OAuth still need http://localhost:8080.
- Skills in `.claude/skills/`: `/speckit-<command>` (Spec Kit, scripts under
  `spec-kit/.specify/scripts/powershell/`) and `/unslop` (UI polish). If you change a Spec Kit
  skill, keep the Codex and Claude copies in sync with the canonical skills under spec-kit/.agents/skills/.

## Single tests

- One pytest test: `.\.venv\Scripts\python.exe -m pytest tests/unit/test_gateway.py -k <name>`
  (pytest `testpaths` is `tests/`; cache goes to artifacts/cache/).
- One Playwright spec, from the root (there is no root package.json; the runner lives in
  frontend/node_modules): `node frontend/node_modules/@playwright/test/cli.js test --config playwright.config.ts tests/e2e/<spec>.spec.ts`.
- A whole suite as CI runs it: `pwsh -File scripts/test/check.ps1 -Suite <static|unit|contract|integration|e2e>`.

## Gotchas

- http://localhost:8080 serves the approved snapshot `artifacts/frontend-active/`, not source.
  UI edits are invisible there until the deploy workflow runs (`artifacts/deploy-*.ps1`).
  Run those with PowerShell 7 (`pwsh`); Windows PowerShell 5 fails on Vite output. A deploy
  script's compose call must include `-f infrastructure/compose/orders.yml`, or the gateway
  loses its Commerce/Messaging keys.
- `frontend/approved-build.sha256` must be generated on Windows: the repo has no
  .gitattributes, so CRLF checkouts change svg/html hashes and a Linux-built manifest won't match.
