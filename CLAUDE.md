# CLAUDE.md

@AGENTS.md

## Claude Code specifics

- Preview: `.claude/launch.json` defines `frontend-source` (Vite `test:serve` on
  http://127.0.0.1:5173, source with HMR, `/api` proxied to :8080). Start it with the preview
  tool by that name. Auth, account changes, selling, uploads and OAuth still need http://localhost:8080.
- Skills in `.claude/skills/`: `/speckit-<command>` (Spec Kit, scripts under
  `spec-kit/.specify/scripts/powershell/`) and `/unslop` (UI polish). If you change a Spec Kit
  skill, keep the Codex and Claude copies in sync with the canonical skills under spec-kit/.agents/skills/.
