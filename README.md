# MarketPilot AI

An autonomous multi-agent AI marketing platform for businesses.

> **Status: Phase 2 — Foundation & Configuration** — Core backend configuration, structured logging with secret redaction, error envelopes, RBAC tenant primitives, and the offline `MockLLMProvider` abstraction are implemented and tested. No AI agents, LangGraph orchestrator workflows, FastAPI routes, database models, or frontend UI exist yet; all items marked *Planned* remain unimplemented.

---

## Vision & Purpose

**MarketPilot AI** aims to help businesses plan, produce, review, and optimize end-to-end marketing campaigns through a coordinated team of specialized AI agents. Instead of relying on disconnected tools or ad-hoc prompts, the platform is designed to bring research, strategy, content creation, creative direction, compliance review, and performance analysis into a single structured workflow.

---

## Master AI Orchestrator *(Planned)*

A central **Master AI Orchestrator** (planned to be built with LangGraph) will coordinate the specialized agents from a shared campaign brief:

- Decompose business goals into structured multi-step marketing tasks.
- Route work between agents in sequence or parallel with shared context.
- Enforce review gates (such as Brand Safety & Compliance checks) before finalizing outputs.
- Track state across campaign stages and produce a cohesive campaign package.

*Not yet implemented.*

---

## Planned Specialized AI Agents *(All Planned — None Implemented Yet)*

MarketPilot AI plans to include **10 specialized AI agents**:

| # | Agent | Planned Responsibility | Status |
| --- | --- | --- | --- |
| 1 | **Market Research** | Analyze market trends, industry context, and competitor positioning. | Planned |
| 2 | **Audience & Persona** | Define target segments, buyer personas, pain points, and messaging angles. | Planned |
| 3 | **Campaign Strategy** | Translate business goals into channel plans, timelines, and campaign objectives. | Planned |
| 4 | **SEO & Keyword** | Research target keywords, search intent, and on-page optimization opportunities. | Planned |
| 5 | **Content & Copywriting** | Draft long-form content, landing page copy, ads, and core campaign messaging. | Planned |
| 6 | **Social Media** | Adapt campaign themes into platform-specific posts, calendars, and hooks. | Planned |
| 7 | **Email Marketing** | Plan and draft email sequences, subject lines, newsletters, and CTAs. | Planned |
| 8 | **Creative Direction** | Propose visual concepts, brand-aligned creative briefs, and asset directions. | Planned |
| 9 | **Analytics & Optimization** | Define KPIs, interpret performance data (when available), and recommend iterations. | Planned |
| 10 | **Brand Safety & Compliance** | Review outputs for tone consistency, factual caution, and policy/compliance risks. | Planned |

---

## Operating Modes *(Planned)*

### Demo Mode — BrewNest Coffee *(Planned)*
- Will use a fictional sample brand, **BrewNest Coffee**, so users can explore the end-to-end marketing workflow without connecting real business data or live external accounts.
- Default template setting in `.env.example`: `DEMO_MODE=true`.

### Real Business Mode *(Planned)*
- Will allow businesses to supply their own brand guidelines, products, target audiences, and campaign objectives to generate tailored marketing plans and assets.

---

## LLM Integration Strategy *(Planned)*

- **Initial Mock Mode *(Planned)*:** Development will begin with a deterministic mock provider (`LLM_PROVIDER=mock` in `.env.example`) so orchestration logic, APIs, and UI flows can be built and tested without live API keys or model costs.
- **Google Gemini Integration *(Planned Later)*:** Live LLM generation via Google Gemini (`GOOGLE_API_KEY` placeholder in `.env.example`) is planned for a later phase.

*No mock or live LLM provider code is implemented yet.*

---

## Planned Technology Stack

| Layer | Planned Technology | Status |
| --- | --- | --- |
| Language & Runtime | **Python 3.12** | Environment ready (`.venv` created) |
| Agent Orchestration | **LangGraph** | Planned (not installed) |
| Backend API | **FastAPI** | Planned (not installed) |
| Database | **PostgreSQL (Neon Cloud)** | Planned (not configured) |
| Frontend | **Next.js** | Planned (not scaffolded) |
| Version Control | **Git and GitHub** | Local Git initialized (GitHub remote not yet configured) |

---

## Current Development Status

**Stage:** Phase 2 — Foundation & Configuration

What exists right now:
- Local Python 3.12.10 virtual environment (`.venv/`) with editable `marketpilot` backend package (`pydantic`, `pydantic-settings`, `pytest`, `pytest-asyncio`, `ruff`)
- Local Git repository (`main` branch) with `.gitignore` and `.env.example`
- Approved Phase 1 architecture decisions (`docs/adr/0001-phase-1-architecture-decisions.md`)
- Backend foundation (`backend/src/marketpilot/`):
  - `core/config.py`: Pydantic `Settings` (Mock Mode requires no API keys)
  - `core/logging.py`: structured JSON logging, correlation IDs, and secret redaction
  - `core/errors.py`: domain exception hierarchy and standard API error envelope
  - `core/tenant.py`: `TenantContext`, `WorkspaceMode`, `Role`, and RBAC permissions
  - `llm/`: provider-agnostic `LLMProvider` protocol, prompt delimiter helper, `MockLLMProvider` (with deterministic failure injection), and factory
- Unit test suite (`backend/tests/unit/`) passing under `pytest`

Not yet started:
- Master AI Orchestrator (LangGraph) — Phase 3
- First 3 AI agents (Market Research, Campaign Strategy, Content & Copywriting) — Phase 4
- BrewNest Coffee Demo Mode fixtures & simulated sink — Phase 5
- PostgreSQL (Neon Cloud) schema & migrations — Phase 6
- FastAPI REST API — Phase 7
- Remaining 7 AI agents — Phase 8
- Next.js frontend dashboard — Phase 9
- Security hardening & Real Business Mode / Gemini integration — Phases 10–11
