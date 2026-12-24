# ADR-0001: MarketPilot AI Phase 1 Architecture Decisions

- **Status:** Approved
- **Date:** 2026-12-24
- **Context:** Phase 1 Complete System Architecture approved prior to Phase 2 (Foundation & Configuration).

## Approved Decisions

| ID | Decision | Approved Choice |
| --- | --- | --- |
| ADR-1 | Repository layout | Monorepo (`backend/` + `frontend/` in `C:\MarketPilot-Next`) |
| ADR-2 | ORM & migrations (Phase 6) | SQLAlchemy 2.0 (async) + Alembic |
| ADR-3 | Dev/test database (Phase 6) | Neon Cloud PostgreSQL directly (`dev` & `test` branches; no local Docker required) |
| ADR-4 | Authentication (Phase 7) | Self-managed Argon2id + short-lived JWT + HttpOnly refresh cookies |
| ADR-5 | MVP async job runner (Phase 7) | FastAPI `BackgroundTasks` + DB polling |
| ADR-6 | LangGraph checkpointing | App-owned `workflow_runs`/`agent_outputs` tables + `langgraph-checkpoint-postgres` in Phase 6 |
| ADR-7 | Frontend UI stack (Phase 9) | Next.js App Router + TypeScript + Tailwind CSS + shadcn/ui |
| ADR-8 | First Real Business Mode pilot | Defer final pick until Phase 10 (suggested: Email or read-only Analytics) |
| ADR-9 | Customer credential encryption | Fernet envelope key via env var in MVP; Cloud KMS before production launch |
| ADR-10 | Node.js version | Verify Next.js compatibility with installed `v26.15.1` in Phase 9, or use Node 22 LTS |
| ADR-11 | Git default branch | Rename `master` to `main` before the initial commit |
| ADR-12 | Gemini integration timing | Stay strictly on `MockLLMProvider` until 3-agent Demo Mode + API works end-to-end |
