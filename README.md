# MarketPilot AI

A multi-agent AI marketing operations platform built with **Python 3.12**, **FastAPI**, **LangGraph**, **SQLAlchemy 2.x Async**, **PostgreSQL (Neon)**, and **React 19 + TypeScript + Vite**.

> **Status: Complete 10-Agent Dual-Provider Implementation (Mock + Google Gemini)** — All **10 specialized AI agents**, **5 deterministic LangGraph workflow intents**, persistent PostgreSQL checkpointing, Argon2id/JWT/rotating-refresh authentication, human-in-the-loop approval gating, a dual-provider LLM architecture (`LLM_PROVIDER=mock` default + official `google-genai` `GeminiLLMProvider`), and a 13-module (14-view) React SaaS dashboard are implemented.
> **Demo Mode remains enforced for external marketing actions: no real social media publishing, ad spend, or email sending are enabled.**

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
│   │   ├── api/                  # FastAPI factory, middleware, deps, 12 routers, DTOs
│   │   ├── auth/                 # Argon2id, JWT, HttpOnly cookies, CSRF, rate limiter
│   │   ├── core/                 # Settings, db_guard, logging/redaction, errors, TenantContext
│   │   ├── db/                   # SQLAlchemy async models (15), repos, session, seed
│   │   ├── demo/                 # BrewNest Workflow A ($500) & Workflow B SEO ($3,000) fixtures
│   │   ├── llm/                  # LLMProvider, Mock, Gemini (google-genai), factory, manager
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
- Required for Neon TEST safety: `APP_ENV=test`, `EXPECTED_DB_ENDPOINT=<verified-test-endpoint>`, `DEMO_MODE=true`, `COOKIE_SECURE=false` (local HTTP dev only)
- **Dual LLM Provider settings:**
  - `LLM_PROVIDER=mock` *(default — offline deterministic fixtures, zero API cost)* or `gemini`
  - `GOOGLE_API_KEY=` *(required only for Gemini Mode; loaded strictly server-side, never sent to the browser)*
  - `GEMINI_MODEL=gemini-3.5-flash-lite` *(configurable; override if your Google AI Studio account uses a different active Flash model)*
  - `GEMINI_MAX_RETRIES=2` *(bounded transient retry limit inside `GeminiLLMProvider`; orchestrator retries are set to `0` under Gemini to avoid multiplying quota usage)*
  - `GEMINI_TIMEOUT_SECONDS=` *(optional; defaults to `LLM_TIMEOUT_SECONDS=30.0`)*
- Frontend requires no `.env` in local Vite dev (`VITE_API_BASE_URL` empty uses same-origin proxy to `http://127.0.0.1:8000`).

---

## Dual LLM Provider Architecture (Mock + Google Gemini)

All 10 agents receive their `LLMProvider` through dependency injection from the centralized `LLMProviderManager` (`backend/src/marketpilot/llm/manager.py`). Agents never instantiate vendor clients directly.

| Capability | Mock Mode (`LLM_PROVIDER=mock`, default) | Gemini Mode (`LLM_PROVIDER=gemini`) |
|---|---|---|
| SDK / Source | Offline `MockLLMProvider` fixtures | Official `google-genai` Python SDK (`GeminiLLMProvider`) |
| API Key Required | No | Yes (`GOOGLE_API_KEY` in backend `.env` only) |
| Structured Output | Pydantic fixture validation | `response_mime_type="application/json"` + `response_json_schema` + strict Pydantic `model_validate_json()` |
| Token Usage & Cost | Deterministic estimate (`$0.000000`) | Real `usage_metadata` counts (no invented pricing math) |
| Failure / Quota Handling | Simulated failure injection | Bounded transient retries; **no retry** on `LLMQuotaExhaustedError` or `LLMAuthenticationError` (HTTP `502` to avoid JWT `401` collisions) |
| Automatic Fallback | N/A | **Disabled** — never silently switches from Gemini to Mock on quota exhaustion |
| External Actions (Demo Mode) | Blocked (`SimulatedExecutionSink`) | Blocked (`SimulatedExecutionSink`); deterministic `BrandSafetyAgent` overrides LLM verdicts |

### Switching Providers
1. **Via environment (startup default):** Set `LLM_PROVIDER=mock` or `LLM_PROVIDER=gemini` (with `GOOGLE_API_KEY`) in root `.env` and restart the backend.
2. **Via Settings UI (runtime, Admin/Owner only):** Open `/settings` → **AI Provider (Dual Mode)**:
   - Displays active provider, server-side key configuration boolean (`Configured` / `Not configured`), model, timeout, and retry limit.
   - Click **Verify Gemini Availability** (`POST /api/v1/llm/verify`) to run a metadata-only `models.get()` probe (**zero generation tokens consumed**). Gemini is **never** reported as connected solely because an API key exists.
   - Click **Switch to Gemini Mode** or **Switch to Mock Mode** (`PATCH /api/v1/llm/provider`; rejects `api_key` payloads with HTTP `422` via `extra="forbid"`).

### Troubleshooting & Free-Tier Quotas
- **`GEMINI_API_KEY_MISSING`:** Add `GOOGLE_API_KEY` to root `.env` on the server and restart the backend. Do not put keys in `frontend/.env*` or browser storage.
- **`LLM_QUOTA_EXHAUSTED` (`429`):** Google AI Studio free-tier rate limits or daily quotas were reached. MarketPilot fails explicitly instead of falling back silently — retry after quota resets or switch manually to Mock Mode in `/settings`.
- **`LLM_AUTHENTICATION_FAILED` (`502`):** Invalid or restricted `GOOGLE_API_KEY`. Returned as HTTP `502` (not `401`) so your browser session is not logged out.
- **`LLM_MODEL_NOT_FOUND`:** Verify `GEMINI_MODEL` matches an active model enabled for your API key.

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

## Verified Real Gemini `FULL_CAMPAIGN` Execution

The platform has completed an end-to-end real Google Gemini (`gemini-3.5-flash-lite`) `FULL_CAMPAIGN` workflow on Neon TEST with zero retries and zero Mock fallback:

- **Workflow Run ID:** `a612dea6-e17e-4409-8be4-ee1b03653efa`
- **Agents executed:** **`9 / 9` completed** on attempt `#1` (`market_research`, `audience_persona`, `campaign_strategy`, `content_copywriting`, `creative_direction`, `social_media`, `email_marketing`, `brand_safety`, `analytics_optimization`; `seo_keyword` intentionally excluded)
- **Real Gemini API calls:** **`9`** (`GEMINI_MAX_RETRIES=0`, orchestrator retries `0`, zero Mock fallback, zero Pydantic validation failures)
- **Token usage & latency:** **`18,073` total tokens** (`12,260` input / `5,813` output), `29,343 ms` summed agent latency
- **Budget validation:** Passed deterministically — exact **`$500.00`** (`instagram` `$200` / `40%`, `email` `$125` / `25%`, `blog_seo` `$100` / `20%`, `paid_search_sim` `$75` / `15%`)
- **Persisted records (Neon TEST only):** `1` `workflow_run` (`llm_provider="gemini"`), `9` `agent_runs`, `9` `agent_outputs`, **`7` draft `content_assets`** (zero published), **`4` `analytics_snapshots`**, **`13` `checkpoints`**, **`2` `audit_logs`**, `0` automatic `approvals`, `0` `integrations`
- **Brand safety & external actions:** Deterministic screening passed across `13` content sources (`findings=0`, `det_flags=0`); zero emails sent, zero social posts published, zero paid ads launched.

*(Note: Individual `GeminiLLMProvider` responses carry real LLM provenance, while `workflow_runs.is_simulated=true` indicates the **Demo Mode** workspace environment — fictional business context and disabled external actions. The UI displays these separately.)*

---

## Automated Testing & Quality Checks

Latest offline baseline: **160 backend pytest tests passed**, Ruff clean, **frontend Vitest suite green**, TypeScript strict check clean, ESLint `0 errors, 2 warnings`, and production Vite build passing.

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

## Important Limitations & Production Requirements

- **BrewNest Coffee is fictional:** All business profile details, products, goals, and workspace defaults represent a synthetic demo brand.
- **No live market research or live analytics:** Unless connected to external research/analytics data sources, `market_research`, `audience_persona`, and `analytics_optimization` outputs are model-generated reasoning over supplied demo context (`data_origin="simulated_demo"`).
- **No real marketing publishing:** Social publishing, email delivery, and paid advertising remain simulated (`SimulatedExecutionSink`, `external_network_called=False`) in Demo Mode regardless of whether Mock or Gemini is active.
- **Demo Mode remains active:** Individual agent and workflow validation with Gemini demonstrates technical integration — **not** production readiness.
- **Gemini free-tier quotas:** Live generation calls are subject to Google AI Studio rate limits and daily quotas; no automatic billing fallback or fabricated pricing math is configured.
- **Single-process runtime state:** In-memory rate limiter, `LLMProviderManager` runtime selection, `SimulatedExecutionSink`, and FastAPI `BackgroundTasks` should be replaced with Redis/persistent storage and a durable job queue before multi-worker production deployment.
- **PostgreSQL RLS & real integrations deferred:** RLS migration `0003` (non-owner DB role), OAuth credential vaults, and explicit `WorkspaceMode.REAL` gates remain future work.
