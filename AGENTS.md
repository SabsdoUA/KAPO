# KAPO workspace

Read README.md for startup and layout. Frontend: frontend/. Backend services: backend/.
Use localhost:8080 for the primary Alpha. Keep service-owned data boundaries.

Spec Kit lives entirely in spec-kit/. Before any Spec Kit task, read the matching
spec-kit/.agents/skills/speckit-<command>/SKILL.md (analyze, checklist, clarify,
constitution, converge, implement, plan, specify, tasks). These files are the
project skills; follow them when that command is requested. Run their scripts
from this workspace root. Source scripts live at spec-kit/.specify/scripts/.
The authoritative feature is spec-kit/specs/001-kapo-marketplace/.
Do not mark future tasks complete without validation. Preserve specification
content unless the user explicitly requests a requirements or planning update.
Historical documents may refer to services/ (now backend/), specs/ (now
spec-kit/specs/) or .specify/ (now spec-kit/.specify/).
Never commit .env, artifacts/, databases, uploads, dependencies or build outputs.
