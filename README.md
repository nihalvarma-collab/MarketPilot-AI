# MarketPilot AI

An autonomous multi-agent AI marketing platform for businesses.

> **Status: Phase 3 — Master AI Orchestrator & Initial 3 Agents** — A working LangGraph `MasterOrchestrator` coordinates **Market Research**, **Campaign Strategy**, and **Content & Copywriting** offline in **Mock / Demo Mode** (fictional BrewNest Coffee data). Remaining 7 agents, database persistence, FastAPI endpoints, Next.js frontend, and Gemini API integration are **planned** and not yet implemented.

---

## Vision & Purpose

**MarketPilot AI** aims to help businesses plan, produce, review, and optimize end-to-end marketing campaigns through a coordinated team of specialized AI agents. Instead of relying on disconnected tools or ad-hoc prompts, the platform is designed to bring research, strategy, content creation, creative direction, compliance review, and performance analysis into a single structured workflow.

---

## Master AI Orchestrator *(Phase 3 Implemented — Mock / Demo Mode)*

A central **Master AI Orchestrator** built with **LangGraph** (`backend/src/marketpilot/orchestration/`) currently coordinates the initial 3-agent workflow offline:

`intake -> market_research -> campaign_strategy -> [content_copywriting] -> finalize_success / finalize_failure`

What it does today:
- Uses a typed shared `WorkflowState` passing validated Pydantic outputs (`MarketResearchReport` → `CampaignStrategyBrief` → `ContentPackage`) and provenance `artifact_id` links between agents.
- Enforces conditional routing (skips copywriting when `include_copywriting=False`, retries transient failures up to `max_retries_per_agent`, halts immediately on non-retryable errors, permission failures, or kill switch).
- Prevents infinite loops with bounded retries, `max_agent_steps`, and LangGraph `recursion_limit`.
- Keeps Demo Mode strictly isolated (`is_simulated=True` enforced; Real Business Mode is blocked until Phase 11) with zero external publishing, emails, ads, or API keys.

*Full 10-agent coordination, LangGraph Postgres checkpointing, and human-approval interrupt queues remain planned for later phases.*

---

## Specialized AI Agents (3 Initial Implemented, 7 Planned)

MarketPilot AI plans to include **10 specialized AI agents**:

| # | Agent | Responsibility | Status |
| --- | --- | --- | --- |
| 1 | **Market Research** | Analyze trends, competitors, and opportunities (`data_origin="simulated_demo"` enforced in Mock Mode). | **Implemented (Mock/Demo)** |
| 2 | **Audience & Persona** | Define target segments, buyer personas, pain points, and messaging angles. | Planned |
| 3 | **Campaign Strategy** | Build campaign brief, channel plan (deterministic 100% share & budget check), timeline, and KPIs. | **Implemented (Mock/Demo)** |
| 4 | **SEO & Keyword** | Research target keywords, search intent, and on-page optimization opportunities. | Planned |
| 5 | **Content & Copywriting** | Draft copy assets aligned with brand voice, screen prohibited claims, flag `requires_approval=True`. | **Implemented (Mock/Demo)** |
| 6 | **Social Media** | Adapt campaign themes into platform-specific posts, calendars, and hooks. | Planned |
| 7 | **Email Marketing** | Plan and draft email sequences, subject lines, newsletters, and CTAs. | Planned |
| 8 | **Creative Direction** | Propose visual concepts, brand-aligned creative briefs, and asset directions. | Planned |
| 9 | **Analytics & Optimization** | Define KPIs, interpret performance data (when available), and recommend iterations. | Planned |
| 10 | **Brand Safety & Compliance** | Review outputs for tone consistency, factual caution, and policy/compliance risks. | Planned |

---

## Operating Modes *(Planned)*

### Demo Mode — BrewNest Coffee *(Active in Mock Mode)*
- Uses a fictional sample brand, **BrewNest Coffee**, so users can explore the 3-agent marketing workflow offline without connecting real business data or live external accounts.
- Default template setting in `.env.example`: `DEMO_MODE=true`.

### Real Business Mode *(Planned)*
- Will allow businesses to supply their own brand guidelines, products, target audiences, and campaign objectives to generate tailored marketing plans and assets.

---

## LLM Integration Strategy *(Planned)*

- **Initial Mock Mode *(Implemented)*:** Runs locally with a deterministic offline mock provider (`LLM_PROVIDER=mock` in `.env.example`) so orchestration logic and tests work without live API keys or model costs.
- **Google Gemini Integration *(Planned Later)*:** Live LLM generation via Google Gemini (`GOOGLE_API_KEY` placeholder in `.env.example`) is planned for a later phase (`LLM_PROVIDER=gemini` currently fails cleanly with `ConfigurationError`).

---

## Planned Technology Stack

| Layer | Planned Technology | Status |
| --- | --- | --- |
| Language & Runtime | **Python 3.12** | Environment ready (`.venv` created) |
| Agent Orchestration | **LangGraph** | Installed (`langgraph>=1.3,<2`) — Phase 3 initial workflow active |
| Backend API | **FastAPI** | Planned (not installed) |
| Database | **PostgreSQL (Neon Cloud)** | Planned (not configured) |
| Frontend | **Next.js** | Planned (not scaffolded) |
| Version Control | **Git and GitHub** | Local Git initialized (GitHub remote not yet configured) |

---

## Running Locally (Mock / Demo Mode)

No `.env` file, API keys, database, or Docker installation are required.

```powershell
# Run the BrewNest Coffee 3-agent demo workflow (summary output)
.\.venv\Scripts\python.exe -m marketpilot.cli

# Print full structured JSON output
.\.venv\Scripts\python.exe -m marketpilot.cli --format json

# Exercise conditional routing (stop after Campaign Strategy)
.\.venv\Scripts\python.exe -m marketpilot.cli --strategy-only
```

## Running Tests & Lint Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml backend/tests -v
.\.venv\Scripts\python.exe -m ruff check --config backend/pyproject.toml backend/src backend/tests
```

---

## Current Development Status

**Stage:** Phase 3 — Master AI Orchestrator & Initial 3 Agents

What exists right now:
- Local Python 3.12.10 virtual environment (`.venv/`) with editable `marketpilot` backend package (`langgraph`, `pydantic`, `pydantic-settings`, `pytest`, `pytest-asyncio`, `ruff`)
- Local Git repository (`main` branch) with `.gitignore` and `.env.example`
- Approved Phase 1 architecture decisions (`docs/adr/0001-phase-1-architecture-decisions.md`)
- Backend foundation (`backend/src/marketpilot/core/` and `llm/`):
  - Pydantic `Settings` (Mock Mode requires no API keys)
  - Structured JSON logging, correlation IDs, and secret redaction
  - Domain exception hierarchy, API error envelopes, and RBAC `TenantContext`
  - Provider-agnostic `LLMProvider` protocol, prompt delimiter helper, and deterministic `MockLLMProvider`
- Phase 3 orchestration (`backend/src/marketpilot/agents/`, `demo/`, `orchestration/`, `cli.py`):
  - Initial 3 agents: **Market Research**, **Campaign Strategy**, **Content & Copywriting**
  - Fictional **BrewNest Coffee** Demo Mode fixtures (`is_simulated=True`, zero external actions)
  - LangGraph `MasterOrchestrator` with shared `WorkflowState`, conditional routing, bounded retries, step limits, kill-switch/RBAC guards, and deterministic Mock Mode runs
- Unit & integration test suite (`backend/tests/`) passing under `pytest`

Not yet started:
- PostgreSQL (Neon Cloud) schema & migrations
- FastAPI REST API
- Remaining 7 AI agents
- Next.js frontend dashboard
- Security hardening, persistent approval queues, & Real Business Mode / Gemini integration
