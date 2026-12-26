# MarketPilot AI — Frontend (Phase 8)

Modern B2B SaaS React + TypeScript console connected to the existing MarketPilot AI Phase 7 FastAPI backend (Demo Mode / `MockLLMProvider`).

## Tech Stack

- React 19 + TypeScript (strict)
- Vite 6 + Tailwind CSS v4
- React Router v7
- TanStack Query v5
- Axios (in-memory access JWT + `HttpOnly` refresh cookie + silent single-flight refresh)
- React Hook Form + Zod
- Recharts
- Lucide React icons
- Vitest + Testing Library

## Installation

```powershell
cd C:\MarketPilot-Next\frontend
npm install
```

## Environment Variables

Copy `.env.example` to `.env.local` (all `.env*` files except `.env.example` are Git-ignored):

```powershell
Copy-Item .env.example .env.local
```

| Variable | Description |
|---|---|
| `VITE_API_BASE_URL` | Leave **empty** in local Vite dev to use the same-origin proxy (`http://localhost:3000` → `http://127.0.0.1:8000`). Set to the deployed HTTPS API origin in production builds. |

> Never put secrets, database URLs, or JWT keys in frontend environment variables.

## Backend Connection (Local Dev)

1. Start the FastAPI backend on `http://127.0.0.1:8000` (using your guarded TEST environment, an ephemeral `SECRET_KEY`, and `COOKIE_SECURE=false` for local HTTP `localhost:3000`):
   ```powershell
   cd C:\MarketPilot-Next\backend
   C:\MarketPilot-Next\.venv\Scripts\python.exe -B -m marketpilot.api.main
   ```
   The backend's default `CORS_ALLOWED_ORIGINS` already allows `http://localhost:3000` and `http://127.0.0.1:3000`.
2. Start the frontend dev server on port `3000`:
   ```powershell
   cd C:\MarketPilot-Next\frontend
   npm run dev
   ```
3. Open `http://localhost:3000`.

The Vite proxy forwards `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000` while preserving `Origin` and `HttpOnly` `SameSite=lax` cookies on `/api/v1/auth`.

## Security Notes

- Access JWTs are stored **strictly in memory** (never in `localStorage` or `sessionStorage`).
- Refresh tokens remain in the backend's `HttpOnly` cookie (`mp_refresh_token`, `Path=/api/v1/auth`).
- Approval decisions never send `decider_role`; the backend derives roles strictly from `TenantContext`.
- Active organization/workspace IDs saved in `localStorage` are UI preferences only and are reconciled against `/api/v1/auth/me` on every session load.
- Demo Mode is enforced everywhere — no real social publishing, ad spend, or external marketing actions occur.

## Available Pages

| Route | Page | Notes |
|---|---|---|
| `/login`, `/register` | Authentication | Argon2id login/register, silent cookie session restore |
| `/` | Dashboard | Real campaign/workflow/approval/agent summaries + Recharts breakdowns |
| `/organizations` | Organizations | Create/switch orgs, add members, update RBAC roles |
| `/workspaces` | Workspaces | Create Demo workspaces, select active, edit limits, toggle kill switch |
| `/profiles` | Business Profile | Create/edit brand profile (handles `404` empty state cleanly) |
| `/campaigns`, `/campaigns/:id` | Campaigns | Search, status filter, create, edit, view linked runs & assets |
| `/workflows` | AI Workflow Center | Launch workflows (`202` + `Idempotency-Key` + BrewNest preset), live polling, agent trace, structured outputs, request simulated approval |
| `/agents` | Agent Monitoring | Real runs/outputs for all **10 active** agents synced with backend `GET /api/v1/agents` (`market_research`, `audience_persona`, `seo_keyword`, `campaign_strategy`, `content_copywriting`, `creative_direction`, `social_media`, `email_marketing`, `brand_safety`, `analytics_optimization`) |
| `/approvals` | Approval Center | Pending approvals, review modal (Approve/Reject), ID lookup for decided/expired records |
| `/assets` | Content Assets | Campaign asset browser, immutable version creation (`v+1`), simulated publishing status |
| `/audit` | Audit Logs | Read-only append-only activity log with exact action filter |
| `/settings` | Settings | User/org/workspace metadata, Demo Mode status, live `/health` & `/ready` probes |

## Known Backend Scope Limits (Not Invented in UI)

- No member email field in `MembershipResponse` (displays `user_id`, `role`, and join date).
- No approval history filter endpoint (`GET /approvals` returns pending approvals only; direct ID lookup is provided).
- No `DELETE` endpoints for campaigns, workspaces, assets, or audit logs.
- No dedicated `analytics_snapshots` read API (simulated snapshots are persisted in PostgreSQL; charts show real campaign, workflow, and token counts only).

## Scripts

```powershell
npm run typecheck   # Strict TypeScript check
npm run lint        # ESLint
npm test            # Vitest unit/integration tests
npm run build       # Production build to dist/
npm run preview     # Serve dist/ on port 3000
```
