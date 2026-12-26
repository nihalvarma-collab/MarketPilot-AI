# MarketPilot AI

A multi-agent AI marketing operations platform built with **Python 3.12**, **FastAPI**, **LangGraph**, **SQLAlchemy 2.x Async**, **PostgreSQL (Neon)**, and **React 19 + TypeScript + Vite**.

> **Status: Complete 10-Agent Demo Mode Portfolio Implementation** — All **10 specialized AI agents**, **5 deterministic LangGraph workflow intents**, persistent PostgreSQL checkpointing, Argon2id/JWT/rotating-refresh authentication, human-in-the-loop approval gating, and a 13-module (14-view) React SaaS dashboard are implemented and verified with `MockLLMProvider`.
> **No real Gemini API calls, live SEO/research calls, real analytics, social media publishing, or email sending are enabled.**

See [docs/architecture.md](docs/architecture.md) for Mermaid architecture, workflow DAG, authentication, and approval-resume sequence diagrams.

---

## Key Features

- **10 Active Specialized Agents** (`10 active`, `0 planned` in `AgentRegistry`):
  1. `market_research` — Market trends, competitors, opportunities, SWOT (`data_origin="simulated_demo"`)
  2. `audience_persona` — ICP personas, pain points, objections, messaging angles (`data_origin="simulated_demo"`)
  3. `seo_keyword` — Keyword clusters, search intent, meta tags, internal linking (`$3,000` Workflow B fixture)
  4. `campaign_strategy` — Channel mix (`100%` sum), exact budget match, timeline, KPIs
  5. `content_copywriting` — Brand-voiced draft copy with prohibited-claim screening (**approval required**)
  6. `creative_direction` — Text-only visual concepts, palettes, typography, image prompts (**approval required**)
  7. `social_media` — Platform drafts + `sim_publish_social` payloads only (**approval required**)
  8. `email_marketing` — Email sequences, A/B variants + `sim_send_email` payloads only (**approval required**)
  9. `brand_safety` — Reviews generated content; deterministic prohibited-claim checks **override** LLM decisions
  10. `analytics_optimization` — Simulated KPI/channel metrics & optimization experiments (`data_origin="simulated_demo"`)
- **5 Deterministic LangGraph Workflow Intents:**
  - `FULL_CAMPAIGN` (9 agents — Workflow A BrewNest `$500.00`)
  - `SEO_CONTENT_STRATEGY` (6 agents — Workflow B BrewNest `$3,000.00`)
  - `CHANNEL_PREPARATION` (6 agents)
  - `STRATEGY_ONLY` (2 agents)
  - `ANALYTICS_REVIEW` (1 agent)
- **Strict Tenant Isolation & Security:**
  - Argon2id password hashing, short-lived HS256 access JWTs (memory only in browser), rotating SHA-256-hashed HttpOnly refresh cookies with family reuse revocation, Origin/Referer CSRF validation.
  - Server-side `TenantContext` resolved from PostgreSQL on every protected request (never trusted from JWT claims or payloads).
  - Strict LangGraph checkpoint serialization (`pickle_fallback=False`, explicit 49-type allowlist, tenant-scoped thread IDs).
  - Human approval gates bound to SHA-256 payload hashes, expiry timestamps (consistent `decided_at` evaluation between gate and `ToolPolicyEngine`), `SELECT ... FOR UPDATE`, multi-approval tracking (`awaiting_approval` until the last pending approval resolves), server-derived `decider_role`, `ToolPolicyEngine`, and `SimulatedExecutionSink` (`external_network_called=False`).
  - Fail-closed campaign budget cap checks, workspace `max_agent_steps_per_run` ceiling, and workspace/global kill switches.
- **Full React SaaS Frontend (`frontend/`):** Login, Register, Dashboard, Organizations, Workspaces, Business Profiles, Campaigns, Campaign Detail, AI Workflows (5 intents + `$500` & `$3,000` presets), Agent Monitoring (10 active agents), Approval Center, Content Assets (immutable versioning), Audit Logs, and Settings, with route-level `React.lazy` code splitting (`521 kB` main chunk, down from `1,046 kB`).

---

## Project Layout

```text
C:\MarketPilot-Next
├── backend/
│   ├── alembic/                  # Migrations 20261224_0001 & 20261224_0002
│   ├── pyproject.toml            # Dependencies, pytest, and Ruff configuration
│   ├── src/marketpilot/
│   │   ├── agents/               # BaseAgent, AgentRegistry, and all 10 agent packages
│   │   ├── api/                  # FastAPI factory, middleware, deps, 11 routers, DTOs
│   │   ├── auth/                 # Argon2id, JWT, HttpOnly cookies, CSRF, rate limiter
│   │   ├── core/                 # Settings, db_guard, logging/redaction, errors, TenantContext
│   │   ├── db/                   # SQLAlchemy async models (15), repos, session, seed
│   │   ├── demo/                 # BrewNest Workflow A ($500) & Workflow B SEO ($3,000) fixtures
│   │   ├── llm/                  # LLMProvider protocol & deterministic MockLLMProvider
│   │   ├── orchestration/        # Planner, state, guards, checkpointer, graph, approval flow
│   │   ├── services/             # auth_service, workflow_service, approval_service
│   │   ├── tools/                # ToolPolicyEngine & SimulatedExecutionSink
│   │   ├── validation/           # Reusable deterministic check_prohibited_claims()
│   │   └── cli.py                # Offline Demo Mode CLI runner
│   └── tests/                    # Unit, integration, and offline API test suites
├── frontend/                     # React 19 + TypeScript + Vite 6 + Tailwind v4
├── docs/
│   ├── architecture.md           # Full architecture & Mermaid diagrams
│   └── adr/                      # Phase 1 ADRs
└── .env.example                  # Safe placeholder environment variables
```

---

## Installation & Setup

```powershell
# Backend (from repository root)
python -m venv .venv
.\.venv\Scripts\pip install -e ".\backend[dev]"

# Frontend
npm --prefix frontend install
```

Copy `.env.example` to `.env` for database-backed local runs (never commit `.env`):
- Required for auth: `SECRET_KEY` (cryptographically random, >= 32 bytes)
- Required for Neon TEST safety: `APP_ENV=test`, `EXPECTED_DB_ENDPOINT=<verified-test-endpoint>`, `DEMO_MODE=true`, `LLM_PROVIDER=mock`, `COOKIE_SECURE=false` (local HTTP dev only)
- Frontend requires no `.env` in local Vite dev (`VITE_API_BASE_URL` empty uses same-origin proxy to `http://127.0.0.1:8000`).

---

## Running Locally (Demo Mode)

### Offline CLI (no DB required)
```powershell
.\.venv\Scripts\python.exe -B -m marketpilot.cli
.\.venv\Scripts\python.exe -B -m marketpilot.cli --format json
.\.venv\Scripts\python.exe -B -m marketpilot.cli --strategy-only
```

### Full Stack (Backend + Frontend)
Start FastAPI via its Windows `SelectorEventLoop` entrypoint (for `psycopg` async):
```powershell
.\.venv\Scripts\python.exe -B -m marketpilot.api.main
```
In a second terminal, start Vite on `http://localhost:3000`:
```powershell
npm --prefix frontend run dev
```

---

## Automated Testing & Quality Checks

Latest offline baseline: **140 backend pytest tests passed**, Ruff clean, **12 frontend Vitest tests passed**, TypeScript strict check clean, ESLint `0 errors, 2 warnings`, and production Vite build passing.

```powershell
# Backend tests & lint
.\.venv\Scripts\python.exe -B -m pytest backend\tests
.\.venv\Scripts\ruff.exe check --config backend\pyproject.toml backend\src backend\tests backend\alembic

# Frontend tests, typecheck, lint & production build
npm --prefix frontend run test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## Known Limitations & Production Requirements

- **Demo Mode only:** All research, personas, SEO volumes, creative briefs, and analytics come from deterministic fictional **BrewNest Coffee** fixtures via `MockLLMProvider`.
- **PostgreSQL RLS deferred:** Planned for future migration `0003` with a non-owner DB role.
- **Single-process MVP components:** In-memory rate limiter, in-memory `SimulatedExecutionSink`, and FastAPI `BackgroundTasks` should be replaced with Redis/gateway rate limiting, persisted action logs, and a durable job queue before multi-worker production deployment.
- **Future Gemini integration:** Implement a live `LLMProvider` adapter with token/cost caps and grounded citation validation; do not replace deterministic safety checks.
- **Real integrations deferred:** Social publishing, email delivery, and live analytics require OAuth flows, KMS-encrypted credential storage, and explicit enablement of `WorkspaceMode.REAL`.
