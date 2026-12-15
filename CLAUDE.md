# CLAUDE.md

Shared project instructions (paths, startup, checks, Spec Kit, rules) live in AGENTS.md, which
Codex also reads. Keep them there; put only Claude Code specifics here.

@AGENTS.md

## Claude Code specifics

- Preview: `.claude/launch.json` defines `frontend-source` (Vite `test:serve` on
  http://127.0.0.1:5173, source with HMR, `/api` proxied to :8080). Start it with the preview
  tool by that name. Auth, uploads and OAuth still need http://localhost:8080.
- Skills in `.claude/skills/`: `/speckit-<command>` (Spec Kit, scripts under
  `spec-kit/.specify/scripts/powershell/`) and `/unslop` (UI polish). If you change a Spec Kit
  skill, make the same change in `.agents/skills/` (Codex) so both agents follow the same steps.
