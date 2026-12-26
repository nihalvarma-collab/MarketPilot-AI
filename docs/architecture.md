# MarketPilot AI — System Architecture

> **Operating Status:** Dual-provider architecture supporting `MockLLMProvider` (default offline Demo Mode) and official `google-genai` `GeminiLLMProvider` (server-side `GOOGLE_API_KEY`, configurable `GEMINI_MODEL`). Real SEO/search APIs, real advertising analytics, and real external social/email publishing are **not implemented** (`DEMO_MODE=true` keeps external actions simulated).

---

## 1. High-Level Platform Architecture

```mermaid
flowchart LR
    UI["React 19 + TS + Vite Frontend<br/>(localhost:3000)"]
    Proxy["Vite Same-Origin Proxy<br/>(/api, /health, /ready)"]
    API["FastAPI Backend<br/>(127.0.0.1:8000, Windows SelectorEventLoop)"]
    Auth["Argon2id + HS256 Access JWT<br/>+ Rotating HttpOnly Refresh Cookie"]
    Orch["LangGraph MasterOrchestrator<br/>(10 Active Agents, 5 Intents)"]
    Mgr["LLMProviderManager<br/>(Centralized Factory & Runtime Switch)"]
    LLM["MockLLMProvider (Default)<br/>| GeminiLLMProvider (google-genai)"]
    Policy["ToolPolicyEngine<br/>(Kill Switch, RBAC, Mode, Budget, SHA-256)"]
    Sink["SimulatedExecutionSink<br/>(external_network_called=False)"]
    DB[("PostgreSQL / Neon<br/>15 Domain Tables + 4 Checkpoint Tables")]

    UI --> Proxy --> API
    API --> Auth
    API --> Orch
    API --> Mgr
    Orch --> Mgr --> LLM
    API --> Policy --> Sink
    Auth --> DB
    API --> DB
    Orch -->|"AsyncPostgresSaver<br/>strict serde, pickle_fallback=False"| DB
```

---

## 2. Five Deterministic Workflow Intents & Agent Dependency Flow

Routing is 100% deterministic in `backend/src/marketpilot/orchestration/planner.py` and `graph.py` (no LLM-generated graph routing).

```mermaid
flowchart TD
    subgraph Full["FULL_CAMPAIGN (9 Agents — Workflow A $500)"]
        F1["market_research"] --> F2["audience_persona"]
        F2 --> F3["campaign_strategy"]
        F3 --> F4["content_copywriting"]
        F4 --> F5["creative_direction"]
        F5 --> F6["social_media"]
        F6 --> F7["email_marketing"]
        F7 --> F8["brand_safety"]
        F8 --> F9["analytics_optimization"]
    end

    subgraph SEO["SEO_CONTENT_STRATEGY (6 Agents — Workflow B $3,000)"]
        S1["market_research"] --> S2["audience_persona"]
        S2 --> S3["seo_keyword"]
        S3 --> S4["campaign_strategy"]
        S4 --> S5["content_copywriting"]
        S5 --> S6["brand_safety"]
    end

    subgraph Chan["CHANNEL_PREPARATION (6 Agents)"]
        C1["campaign_strategy"] --> C2["content_copywriting"]
        C2 --> C3["social_media"]
        C3 --> C4["email_marketing"]
        C4 --> C5["creative_direction"]
        C5 --> C6["brand_safety"]
    end

    subgraph Strat["STRATEGY_ONLY (2 Agents)"]
        T1["market_research"] --> T2["campaign_strategy"]
    end

    subgraph An["ANALYTICS_REVIEW (1 Agent)"]
        A1["analytics_optimization"]
    end
```

---

## 3. Specialized 10-Agent Registry (`10 active`, `0 planned`)

| Agent ID | Output Schema | Allowed Tools | Approval Required | Demo Mode Notes |
|---|---|---|---|---|
| `market_research` | `MarketResearchReport` | `read_demo_fixtures` | No | Enforces `data_origin="simulated_demo"` |
| `audience_persona` | `AudiencePersonaReport` | `()` | No | Enforces `data_origin="simulated_demo"` |
| `seo_keyword` | `SeoKeywordPlan` | `read_demo_fixtures` | No | Separate `$3,000` fixture for Workflow B |
| `campaign_strategy` | `CampaignStrategyBrief` | `budget_calculator` | No | Shares sum to `100%`; budget matches request |
| `content_copywriting` | `ContentPackage` | `brand_safety_check`, `sim_record_draft` | **Yes** | Drafts only; prohibited-claim screening |
| `creative_direction` | `CreativeBriefPackage` | `()` | **Yes** | Text-only visual briefs & prompts (no image API) |
| `social_media` | `SocialMediaPlan` | `sim_publish_social` | **Yes** | Draft payloads only; never publishes inside agent |
| `email_marketing` | `EmailSequencePlan` | `sim_send_email` | **Yes** | Draft payloads only; never sends inside agent |
| `brand_safety` | `BrandSafetyReviewReport` | `brand_safety_check` | Conditional | Deterministic block overrides LLM decision |
| `analytics_optimization` | `AnalyticsOptimizationReport` | `sim_record_analytics` | No | Enforces `data_origin="simulated_demo"` |

All upstream outputs and business profile fields passed to agents are wrapped in `UntrustedContextBlock`.

---

## 4. Authentication & Tenant Isolation Flow

```mermaid
sequenceDiagram
    participant B as Browser (React)
    participant A as FastAPI
    participant D as PostgreSQL

    B->>A: POST /api/v1/auth/login (email, password)
    A->>D: Lookup user (dummy Argon2id verify if missing)
    A->>A: Verify Argon2id hash (reject demo placeholder)
    A->>D: Store SHA-256 hash of opaque refresh token
    A-->>B: Access JWT (in memory only) + HttpOnly refresh cookie

    B->>A: POST /api/v1/auth/refresh (Origin/Referer CSRF check)
    A->>D: SELECT FOR UPDATE + rotate refresh token
    Note over A,D: On REFRESH_TOKEN_REUSED, commit family revocation -> 401
    A-->>B: New Access JWT + rotated HttpOnly cookie

    B->>A: GET/POST /api/v1/workspaces/{ws_id}/... (Bearer JWT)
    A->>D: Resolve TenantContext from DB Workspace + Membership
    A->>A: Enforce RBAC + TenantScopedRepository predicates
```

JWT access tokens contain **identity claims only** (`sub`, `jti`, `iat`, `exp`, `iss`, `aud`, `typ`). `organization_id`, `workspace_id`, and `role` are always loaded server-side from PostgreSQL.

---

## 5. Human-in-the-Loop Approval & Resume Flow

```mermaid
sequenceDiagram
    participant U as Marketer
    participant AP as Approver
    participant S as approval_service
    participant G as ApprovalWorkflowStub (LangGraph)
    participant P as ToolPolicyEngine
    participant K as SimulatedExecutionSink
    participant D as PostgreSQL

    U->>S: POST /workflows/{id}/approvals (tool, agent, payload)
    S->>S: Verify tool exists, Demo-safe, & allowed for agent
    S->>G: astart(thread_id=mp:org:...:ws:...:approval:...)
    G-->>S: interrupt() -> awaiting_approval (0 sink calls)
    S->>D: Save Approval(pending, sha256) + workflow awaiting_approval

    AP->>S: POST /approvals/{id}/decide (no decider_role accepted)
    S->>D: SELECT ... FOR UPDATE (serialize concurrent decisions)
    S->>S: Verify tenant thread binding, expiry, SHA-256, server role
    S->>G: aresume(Command(resume=decision))
    Note over G: Already-completed prepare_action is NOT rerun
    G->>P: evaluate(kill switch, allowlist, RBAC, mode, budget, approval)
    P-->>G: allowed=True
    G->>K: execute_approved_action(idempotency_key)
    K-->>G: SimulatedActionRecord(external_network_called=False)
    S->>D: Update Approval, ContentAsset, WorkflowRun, AuditLog
```

---

## 6. Database Schema Overview (Migrations `20261224_0001` & `20261224_0002`)

15 domain tables + 4 LangGraph checkpoint tables:
- **Identity & Tenancy:** `users`, `organizations`, `organization_memberships`, `workspaces`, `business_profiles`, `refresh_tokens`
- **Campaigns & Orchestration:** `campaigns`, `workflow_runs`, `agent_runs`, `agent_outputs`
- **Governance, Assets & Analytics:** `content_assets`, `approvals`, `analytics_snapshots`, `integrations` (`0` rows in Demo Mode), `audit_logs` (append-only)
- **LangGraph Checkpointer (`langgraph-checkpoint-postgres`):** `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` (`0–9`)

Composite `(organization_id, workspace_id, ...)` foreign keys enforce tenant integrity at the database layer.

---

## 7. Security Boundaries, Limitations & Future Roadmap

### Implemented Today (Demo Mode)
- Strict checkpoint serialization (`JsonPlusSerializer`, `pickle_fallback=False`, 49 explicitly allowlisted types, zero `__main__` leakage).
- Tenant-aware thread IDs (`mp:org:<org>:ws:<ws>:<kind>:<id>`) checked on both state and metadata.
- Deterministic brand-safety prohibited-claim checks outside LLM prompts.
- Campaign budget cap check (`budget_usd <= campaign.budget_cap_usd`), workspace step cap check (`min(settings, workspace.max_agent_steps_per_run)`), and workspace/global kill switches.
- Fail-closed approval request validation blocking `real_*` external tools and disallowed `(agent_id, tool_name)` pairs before pausing.
- Multi-approval support per workflow (`list_for_workflow()` keeps `workflow_run.status = "awaiting_approval"` until the final pending approval is resolved).
- Consistent `decided_at` evaluation timestamp shared between `_human_approval_gate()` and `ToolPolicyEngine.evaluate()` in `approval_flow.py`.
- `extra="forbid"` DTOs preventing mass assignment and `decider_role` smuggling.
- Route-level `React.lazy` + `<Suspense>` code splitting in `frontend/src/routes/AppRoutes.tsx` (main chunk `1,046.07 kB -> 521.24 kB`, `-50.2%`; Recharts isolated in its own async chunk `434.24 kB`; page chunks `2.92–15.56 kB`).
- Zero real external publishing, email sending, ads, or paid API usage.

### Dual-Provider Security & Cost Controls
- **Server-side keys only:** `GOOGLE_API_KEY` is loaded via `pydantic-settings` (`SecretStr`), never returned from `/health`, `/ready`, `/api/v1/llm/status`, logs, or exceptions, and never accepted from frontend requests (`extra="forbid"`).
- **Single retry budget under Gemini:** `GeminiLLMProvider` handles bounded transient retries (`GEMINI_MAX_RETRIES`); `workflow_service.py` sets orchestrator `max_retries_per_agent=0` for Gemini so retries do not multiply quota consumption.
- **No silent fallback & non-overridable safety:** Exhausted quota (`LLMQuotaExhaustedError`, non-retryable `429`) and auth failure (`LLMAuthenticationError`, non-retryable `502`) fail explicitly; users switch manually to Mock Mode. Deterministic `BrandSafetyAgent` prohibited-claim screening, budget caps, tool allowlists, and `SimulatedExecutionSink` remain enforced identically across both providers.
- **Metadata-only verification:** `POST /api/v1/llm/verify` calls `models.get()` (**zero generation tokens**); Gemini is never marked `connected` solely because an API key is configured.
- **UI provenance separation:** `WorkflowsPage` distinguishes LLM provider (`LLM: Gemini (Real AI)` vs `LLM: Mock (Simulated)`) from workspace execution mode (`Demo Mode · External Actions Disabled`) without altering persisted `is_simulated` semantics.

### Verified Real Gemini `FULL_CAMPAIGN` Run (Neon TEST)
- Run ID: `a612dea6-e17e-4409-8be4-ee1b03653efa` (`gemini-3.5-flash-lite`, `GEMINI_MAX_RETRIES=0`, zero Mock fallback)
- `9 / 9` agents completed on attempt `#1` (`18,073` total tokens: `12,260` in / `5,813` out; `29,343 ms` summed latency)
- Budget validation passed at exact `$500.00` (`$200` Instagram, `$125` Email, `$100` Blog SEO, `$75` Paid Search)
- Persisted `7` draft `content_assets`, `4` `analytics_snapshots`, `13` `checkpoints`, `2` `audit_logs`, `0` automatic `approvals`, `0` `integrations`

### Known Architectural Limitations (Before Production)
1. **Fictional Demo Data & Model-Generated Reasoning:** BrewNest Coffee is fictional; market research outputs are model-generated (not live web/market feeds), and analytics use supplied simulated demo data. Individual validation does not imply production readiness.
2. **PostgreSQL RLS (Migration `0003`):** Deferred; requires a dedicated non-owner DB runtime role.
3. **Single-process MVP state:** Auth rate limiter, `LLMProviderManager` runtime selection, and `SimulatedExecutionSink` are in-process memory; workflow execution uses FastAPI `BackgroundTasks` rather than Celery/ARQ/Temporal.
4. **Telemetry N+1 fetches:** `DashboardPage` and `AgentsPage` fan out per-workflow `agent-runs` / `outputs` requests; add a server-side aggregate endpoint before high volume.
5. **No dedicated `analytics_snapshots` HTTP endpoint:** Simulated snapshots are persisted in PostgreSQL (`analytics_snapshots`), with no public read endpoint yet.
6. **Real Platform Integrations:** Implement OAuth flows, KMS-encrypted credential storage inside `integrations`, webhook delivery reconciliation, and explicit opt-in gates for `WorkspaceMode.REAL`.
