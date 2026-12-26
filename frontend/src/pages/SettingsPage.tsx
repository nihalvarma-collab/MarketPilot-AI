import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, Cpu, Layers, RefreshCw, ShieldCheck, User } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { ErrorAlert } from '../components/ui/Feedback'
import { formatDateTime, humanizeLabel } from '../lib/format'
import { infraApi, llmApi, organizationsApi, workspacesApi } from '../services/api'
import type { LLMProviderName, LLMProviderState } from '../types/api'

function providerBadgeTone(state: LLMProviderState) {
  if (state === 'ready' || state === 'connected') return 'emerald' as const
  if (state === 'configured_unverified') return 'amber' as const
  if (state === 'unavailable') return 'rose' as const
  return 'neutral' as const
}

function providerStateLabel(state: LLMProviderState): string {
  switch (state) {
    case 'ready':
      return 'Offline Ready'
    case 'connected':
      return 'Verified Available'
    case 'configured_unverified':
      return 'Configured (Unverified)'
    case 'unavailable':
      return 'Unavailable'
    case 'unconfigured':
      return 'Not Configured'
  }
}

export function SettingsPage() {
  const { user, activeOrg, activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const canSwitchProvider = activeRole === 'admin' || activeRole === 'owner'

  const healthQuery = useQuery({
    queryKey: ['infra', 'health'],
    queryFn: infraApi.health,
  })
  const llmStatusQuery = useQuery({
    queryKey: ['llm', 'status'],
    queryFn: llmApi.status,
  })
  const selectProviderMutation = useMutation({
    mutationFn: (provider: LLMProviderName) => llmApi.selectProvider(provider),
    onSuccess: (next) => {
      queryClient.setQueryData(['llm', 'status'], next)
      queryClient.invalidateQueries({ queryKey: ['infra', 'health'] })
      toast.success(
        'LLM provider updated',
        `Active provider set to ${next.active_provider === 'gemini' ? 'Google Gemini Mode' : 'Mock Mode'}.`,
      )
    },
    onError: (err) => toast.error('Could not switch provider', (err as Error).message),
  })
  const verifyProviderMutation = useMutation({
    mutationFn: () => llmApi.verify('gemini'),
    onSuccess: (next) => {
      queryClient.setQueryData(['llm', 'status'], next)
      const gemini = next.providers.find((p) => p.name === 'gemini')
      if (gemini?.status === 'connected') {
        toast.success('Gemini verified', 'Model metadata check succeeded (0 generation tokens).')
      } else {
        toast.error('Gemini unavailable', gemini?.details ?? 'Could not verify Gemini.')
      }
    },
    onError: (err) => toast.error('Verification failed', (err as Error).message),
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
          {(() => {
            const active =
              llmStatusQuery.data?.active_provider ?? healthQuery.data?.llm_provider ?? 'mock'
            return (
              <p className="text-xs leading-relaxed text-slate-400">
                Execution runs in <strong>Demo Mode</strong> (fictional business context; external
                social publishing, email sending, and paid ad actions are disabled). Active LLM:{' '}
                <strong>
                  {active === 'gemini'
                    ? 'Gemini Mode (real LLM-generated responses)'
                    : 'Mock Mode (simulated deterministic outputs)'}
                </strong>
                . Admin and Owner roles can switch between Mock and Gemini below.
              </p>
            )
          })()}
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
                {llmStatusQuery.data?.active_provider ?? healthQuery.data?.llm_provider ?? 'mock'}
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

        <Card className="space-y-4 lg:col-span-2">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Cpu className="h-5 w-5 text-indigo-400" aria-hidden="true" />
              <div>
                <h2 className="text-base font-semibold text-white">
                  AI Provider (Dual Mode: Mock + Google Gemini)
                </h2>
                <p className="text-xs text-slate-400">
                  API keys stay strictly on the backend server — never entered or stored in the browser.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {llmStatusQuery.isSuccess ? (
                <Badge tone={llmStatusQuery.data.active_provider === 'gemini' ? 'blue' : 'violet'}>
                  Active:{' '}
                  {llmStatusQuery.data.active_provider === 'gemini' ? 'Gemini Mode' : 'Mock Mode'}
                </Badge>
              ) : llmStatusQuery.isError ? (
                <StatusBadge status="error" />
              ) : (
                <Badge tone="amber">Checking…</Badge>
              )}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => verifyProviderMutation.mutate()}
                isLoading={verifyProviderMutation.isPending}
                disabled={!llmStatusQuery.data?.gemini_configured}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Verify Gemini Availability
              </Button>
            </div>
          </div>

          {llmStatusQuery.isError ? (
            <ErrorAlert
              title="Could not load LLM provider status"
              error={llmStatusQuery.error}
              onRetry={() => llmStatusQuery.refetch()}
            />
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-2.5 text-xs text-slate-300">
                <span>
                  Gemini API Key:{' '}
                  <strong
                    className={
                      llmStatusQuery.data?.gemini_configured
                        ? 'text-emerald-300'
                        : 'text-amber-300'
                    }
                  >
                    {llmStatusQuery.data?.gemini_configured ? 'Configured (server-side)' : 'Not configured'}
                  </strong>
                </span>
                <span>
                  Model:{' '}
                  <code className="text-indigo-300">
                    {llmStatusQuery.data?.gemini_model ?? 'gemini-3.5-flash-lite'}
                  </code>
                </span>
                <span>
                  Timeout:{' '}
                  <code className="text-slate-200">
                    {llmStatusQuery.data?.gemini_timeout_seconds ?? 30}s
                  </code>
                </span>
                <span>
                  Max Retries:{' '}
                  <code className="text-slate-200">
                    {llmStatusQuery.data?.gemini_max_retries ?? 2}
                  </code>
                </span>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                {(llmStatusQuery.data?.providers ?? []).map((provider) => {
                  const isActive = llmStatusQuery.data?.active_provider === provider.name
                  const isDisabled =
                    !canSwitchProvider ||
                    selectProviderMutation.isPending ||
                    isActive ||
                    (provider.name === 'gemini' && !provider.configured)
                  return (
                    <div
                      key={provider.name}
                      className={`flex flex-col justify-between gap-3 rounded-xl border p-4 ${
                        isActive
                          ? 'border-indigo-500/50 bg-indigo-950/20'
                          : 'border-slate-800 bg-slate-950/50'
                      }`}
                    >
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-sm font-semibold text-white">{provider.label}</h3>
                          <Badge tone={providerBadgeTone(provider.status)}>
                            {providerStateLabel(provider.status)}
                          </Badge>
                        </div>
                        <p className="font-mono text-[11px] text-slate-400">
                          Model: {provider.model_name}
                        </p>
                        <p className="text-xs leading-relaxed text-slate-300">{provider.details}</p>
                        <p className="text-[11px] leading-relaxed text-slate-500">
                          {provider.quota_note}
                        </p>
                        {provider.last_verified_at ? (
                          <p className="text-[11px] text-slate-500">
                            Last verified: {formatDateTime(provider.last_verified_at)}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex items-center justify-between gap-2 pt-1">
                        {isActive ? (
                          <Badge tone="blue">Currently Active</Badge>
                        ) : (
                          <Button
                            size="sm"
                            variant={provider.name === 'gemini' ? 'primary' : 'secondary'}
                            disabled={isDisabled}
                            isLoading={
                              selectProviderMutation.isPending &&
                              selectProviderMutation.variables === provider.name
                            }
                            onClick={() => selectProviderMutation.mutate(provider.name)}
                          >
                            Switch to {provider.name === 'gemini' ? 'Gemini Mode' : 'Mock Mode'}
                          </Button>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>

              <p className="text-[11px] leading-relaxed text-slate-500">
                {canSwitchProvider
                  ? 'Gemini Mode is subject to Google AI Studio free-tier rate limits and quotas. If quota is exhausted, MarketPilot will return an explicit error and never silently fall back to Mock Mode — switch manually above if needed.'
                  : 'Switching LLM providers requires Admin or Owner role.'}
                {' '}External publishing, email sending, and real ad spend remain blocked in Demo Mode regardless of provider.
              </p>
            </>
          )}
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
