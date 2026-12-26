import { useQuery } from '@tanstack/react-query'
import { Building2, Layers, ShieldCheck, User } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Card, PageHeader } from '../components/ui/Card'
import { formatDateTime, humanizeLabel } from '../lib/format'
import { infraApi, organizationsApi, workspacesApi } from '../services/api'

export function SettingsPage() {
  const { user, activeOrg, activeWorkspace, activeRole } = useAuth()

  const healthQuery = useQuery({
    queryKey: ['infra', 'health'],
    queryFn: infraApi.health,
  })
  const readyQuery = useQuery({
    queryKey: ['infra', 'ready'],
    queryFn: infraApi.ready,
    retry: 1,
  })
  const orgQuery = useQuery({
    queryKey: ['organization', activeOrg?.organization_id],
    queryFn: () => organizationsApi.get(activeOrg!.organization_id),
    enabled: Boolean(activeOrg?.organization_id),
  })
  const wsQuery = useQuery({
    queryKey: ['workspace', activeWorkspace?.id],
    queryFn: () => workspacesApi.get(activeWorkspace!.id),
    enabled: Boolean(activeWorkspace?.id),
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Account identity, active tenant metadata, and Demo Mode safety status."
        badge={<DemoModeBadge />}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2.5">
            <User className="h-5 w-5 text-blue-400" aria-hidden="true" />
            <h2 className="text-base font-semibold text-white">User Profile</h2>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">Full Name</dt>
              <dd className="mt-0.5 text-slate-100">{user?.full_name ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Email</dt>
              <dd className="mt-0.5 text-slate-100">{user?.email ?? '—'}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs text-slate-500">User ID</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-300">{user?.id ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Account Status</dt>
              <dd className="mt-1">
                <Badge tone={user?.is_active ? 'emerald' : 'rose'}>
                  {user?.is_active ? 'Active' : 'Inactive'}
                </Badge>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Active Role</dt>
              <dd className="mt-1">
                <Badge tone="blue">{activeRole ? humanizeLabel(activeRole) : '—'}</Badge>
              </dd>
            </div>
          </dl>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-5 w-5 text-violet-400" aria-hidden="true" />
            <h2 className="text-base font-semibold text-white">Demo Mode &amp; Runtime Status</h2>
          </div>
          <p className="text-xs leading-relaxed text-slate-400">
            MarketPilot AI is running in simulated <strong>Demo Mode</strong> backed by{' '}
            <code>MockLLMProvider</code>. Real social publishing, ad spend, email sends, and paid
            LLM API calls are disabled.
          </p>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">API Liveness (/health)</dt>
              <dd className="mt-1">
                {healthQuery.isSuccess ? (
                  <StatusBadge status={healthQuery.data.status} />
                ) : healthQuery.isError ? (
                  <StatusBadge status="error" />
                ) : (
                  <Badge tone="amber">Checking…</Badge>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">API Readiness (/ready)</dt>
              <dd className="mt-1">
                {readyQuery.isSuccess ? (
                  <StatusBadge status={readyQuery.data.status} />
                ) : readyQuery.isError ? (
                  <StatusBadge status="error" />
                ) : (
                  <Badge tone="amber">Checking…</Badge>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">LLM Provider</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-200">
                {healthQuery.data?.llm_provider ?? 'mock'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Token Storage</dt>
              <dd className="mt-0.5 text-xs text-emerald-300">
                Access JWT in memory · HttpOnly cookie
              </dd>
            </div>
          </dl>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-5 w-5 text-indigo-400" aria-hidden="true" />
            <h2 className="text-base font-semibold text-white">Active Organization</h2>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">Name</dt>
              <dd className="mt-0.5 text-slate-100">{orgQuery.data?.name ?? activeOrg?.name ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Slug</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-300">
                {orgQuery.data?.slug ?? activeOrg?.slug ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Plan Tier</dt>
              <dd className="mt-0.5 text-slate-200">
                {humanizeLabel(orgQuery.data?.plan_tier ?? 'demo')}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Created</dt>
              <dd className="mt-0.5 text-xs text-slate-400">
                {formatDateTime(orgQuery.data?.created_at)}
              </dd>
            </div>
          </dl>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center gap-2.5">
            <Layers className="h-5 w-5 text-emerald-400" aria-hidden="true" />
            <h2 className="text-base font-semibold text-white">Active Workspace</h2>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">Name</dt>
              <dd className="mt-0.5 text-slate-100">
                {wsQuery.data?.name ?? activeWorkspace?.name ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Mode</dt>
              <dd className="mt-1">
                <Badge tone="violet">
                  {humanizeLabel(wsQuery.data?.workspace_mode ?? activeWorkspace?.workspace_mode)}
                </Badge>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Monthly Budget Cap</dt>
              <dd className="mt-0.5 font-mono text-xs text-slate-200">
                {wsQuery.data?.monthly_budget_cap_usd != null
                  ? `$${wsQuery.data.monthly_budget_cap_usd}`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Kill Switch</dt>
              <dd className="mt-1">
                <Badge
                  tone={
                    (wsQuery.data?.kill_switch_active ?? activeWorkspace?.kill_switch_active)
                      ? 'rose'
                      : 'emerald'
                  }
                >
                  {(wsQuery.data?.kill_switch_active ?? activeWorkspace?.kill_switch_active)
                    ? 'Active (Halted)'
                    : 'Off'}
                </Badge>
              </dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  )
}
