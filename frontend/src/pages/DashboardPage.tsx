import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  Bot,
  CheckSquare,
  Megaphone,
  ScrollText,
  Sparkles,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useAuth } from '../app/AuthContext'
import { DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader, StatCard } from '../components/ui/Card'
import { CardSkeleton, EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { hasPermission } from '../lib/constants'
import { formatCurrency, formatDateTime, humanizeLabel } from '../lib/format'
import { approvalsApi, auditApi, campaignsApi, workflowsApi } from '../services/api'

const STATUS_CHART_COLORS: Record<string, string> = {
  completed: '#10b981',
  active: '#10b981',
  approved: '#10b981',
  simulated_published: '#10b981',
  failed: '#ef4444',
  rejected: '#ef4444',
  expired: '#ef4444',
  cancelled: '#ef4444',
  error: '#ef4444',
  awaiting_approval: '#f59e0b',
  pending: '#f59e0b',
  pending_approval: '#f59e0b',
  paused: '#f59e0b',
  running: '#3b82f6',
  queued: '#3b82f6',
  retrying: '#3b82f6',
  draft: '#8b5cf6',
  planned: '#8b5cf6',
  archived: '#64748b',
}

function getStatusChartColor(status: string): string {
  return STATUS_CHART_COLORS[status.toLowerCase()] ?? '#64748b'
}

export function DashboardPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const workspaceId = activeWorkspace?.id ?? ''
  const canViewAudit = hasPermission(activeRole, 'view_audit_logs')

  const campaignsQuery = useQuery({
    queryKey: ['campaigns', workspaceId],
    queryFn: () => campaignsApi.list(workspaceId, { limit: 100 }),
    enabled: Boolean(workspaceId),
  })

  const workflowsQuery = useQuery({
    queryKey: ['workflows', workspaceId],
    queryFn: () => workflowsApi.list(workspaceId, { limit: 50 }),
    enabled: Boolean(workspaceId),
  })

  const approvalsQuery = useQuery({
    queryKey: ['approvals', 'pending', workspaceId],
    queryFn: () => approvalsApi.listPending(workspaceId, 50),
    enabled: Boolean(workspaceId),
  })

  const auditQuery = useQuery({
    queryKey: ['audit', workspaceId, 'recent'],
    queryFn: () => auditApi.list(workspaceId, { limit: 8 }),
    enabled: Boolean(workspaceId) && canViewAudit,
  })

  // Aggregate real agent runs from the latest 10 workflows (no fabricated metrics).
  const latestWorkflowIds = useMemo(
    () => (workflowsQuery.data ?? []).slice(0, 10).map((w) => w.id),
    [workflowsQuery.data],
  )

  const agentSummaryQuery = useQuery({
    queryKey: ['agent-runs', 'summary', workspaceId, latestWorkflowIds],
    queryFn: async () => {
      const results = await Promise.all(
        latestWorkflowIds.map((wfId) => workflowsApi.listAgentRuns(workspaceId, wfId)),
      )
      return results.flat()
    },
    enabled: Boolean(workspaceId) && latestWorkflowIds.length > 0,
  })

  const campaignStatusData = useMemo(() => {
    const counts = new Map<string, number>()
    for (const c of campaignsQuery.data ?? []) {
      counts.set(c.status, (counts.get(c.status) ?? 0) + 1)
    }
    return Array.from(counts.entries()).map(([status, count]) => ({
      status,
      name: humanizeLabel(status),
      count,
    }))
  }, [campaignsQuery.data])

  const workflowStatusData = useMemo(() => {
    const counts = new Map<string, number>()
    for (const w of workflowsQuery.data ?? []) {
      counts.set(w.status, (counts.get(w.status) ?? 0) + 1)
    }
    return Array.from(counts.entries()).map(([status, count]) => ({
      status,
      name: humanizeLabel(status),
      count,
    }))
  }, [workflowsQuery.data])

  if (!activeWorkspace) {
    return (
      <EmptyState
        title="No active workspace"
        description="Select or create a workspace to view your MarketPilot AI dashboard."
      />
    )
  }

  const totalCampaigns = campaignsQuery.data?.length ?? 0
  const totalWorkflows = workflowsQuery.data?.length ?? 0
  const pendingApprovals = approvalsQuery.data?.length ?? 0
  const totalAgentRuns = agentSummaryQuery.data?.length ?? 0
  const completedAgentRuns = (agentSummaryQuery.data ?? []).filter(
    (r) => r.status === 'completed',
  ).length
  const totalTokens = (agentSummaryQuery.data ?? []).reduce(
    (sum, r) => sum + r.input_tokens + r.output_tokens,
    0,
  )

  const hasError =
    campaignsQuery.isError || workflowsQuery.isError || approvalsQuery.isError

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Real-time snapshot of your active workspace backed directly by MarketPilot AI APIs."
        badge={<DemoModeBadge compact />}
        actions={
          <>
            <Link to="/workflows">
              <Button>
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                Launch AI Workflow
              </Button>
            </Link>
            <Link to="/campaigns">
              <Button variant="secondary">Manage Campaigns</Button>
            </Link>
          </>
        }
      />

      {hasError ? (
        <ErrorAlert
          title="Could not load some dashboard metrics"
          error={campaignsQuery.error ?? workflowsQuery.error ?? approvalsQuery.error}
          onRetry={() => {
            campaignsQuery.refetch()
            workflowsQuery.refetch()
            approvalsQuery.refetch()
          }}
        />
      ) : null}

      {/* KPI Cards (strictly derived from real backend responses) */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Campaigns"
          value={campaignsQuery.isLoading ? '…' : totalCampaigns}
          hint="Simulated Demo Mode campaigns"
          icon={<Megaphone className="h-4 w-4" aria-hidden="true" />}
          accent="blue"
        />
        <StatCard
          label="Workflow Runs"
          value={workflowsQuery.isLoading ? '…' : totalWorkflows}
          hint={
            workflowsQuery.data?.some((w) => w.status === 'awaiting_approval')
              ? 'Includes runs awaiting approval'
              : 'Persisted LangGraph executions'
          }
          icon={<Sparkles className="h-4 w-4" aria-hidden="true" />}
          accent="violet"
        />
        <StatCard
          label="Pending Approvals"
          value={approvalsQuery.isLoading ? '…' : pendingApprovals}
          hint="Human-in-the-loop gates"
          icon={<CheckSquare className="h-4 w-4" aria-hidden="true" />}
          accent={pendingApprovals > 0 ? 'amber' : 'emerald'}
        />
        <StatCard
          label="Agent Runs (Recent 10)"
          value={agentSummaryQuery.isLoading ? '…' : totalAgentRuns}
          hint={
            agentSummaryQuery.isLoading
              ? 'Loading recent agent runs…'
              : `${completedAgentRuns} completed · ${totalTokens.toLocaleString()} simulated tokens`
          }
          icon={<Bot className="h-4 w-4" aria-hidden="true" />}
          accent="emerald"
        />
      </div>

      {/* Real Backend Breakdown Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">Campaigns by Status</h2>
              <p className="text-xs text-slate-400">Live counts from workspace campaigns</p>
            </div>
          </div>
          {campaignsQuery.isLoading ? (
            <CardSkeleton lines={4} />
          ) : campaignStatusData.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-400">
              No campaigns created yet. Create a campaign to see status breakdown.
            </p>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={campaignStatusData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      border: '1px solid #334155',
                      borderRadius: '0.75rem',
                      color: '#FFFFFF',
                    }}
                    labelStyle={{ color: '#FFFFFF' }}
                    itemStyle={{ color: '#FFFFFF' }}
                  />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {campaignStatusData.map((entry) => (
                      <Cell key={entry.status} fill={getStatusChartColor(entry.status)} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card>
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">Workflows by Status</h2>
              <p className="text-xs text-slate-400">Live counts from persisted workflow runs</p>
            </div>
          </div>
          {workflowsQuery.isLoading ? (
            <CardSkeleton lines={4} />
          ) : workflowStatusData.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-400">
              No workflows started yet. Launch a workflow to track execution status.
            </p>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={workflowStatusData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      border: '1px solid #334155',
                      borderRadius: '0.75rem',
                      color: '#FFFFFF',
                    }}
                    labelStyle={{ color: '#FFFFFF' }}
                    itemStyle={{ color: '#FFFFFF' }}
                  />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {workflowStatusData.map((entry) => (
                      <Cell key={entry.status} fill={getStatusChartColor(entry.status)} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Recent Campaigns & Recent Activity */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Recent Campaigns</h2>
            <Link
              to="/campaigns"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:text-indigo-300"
            >
              View all <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          {campaignsQuery.isLoading ? (
            <TableSkeleton rows={3} />
          ) : (campaignsQuery.data ?? []).length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-400">No campaigns yet.</p>
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {(campaignsQuery.data ?? []).slice(0, 5).map((camp) => (
                <li key={camp.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <Link
                      to={`/campaigns/${camp.id}`}
                      className="block truncate text-sm font-medium text-slate-100 hover:text-indigo-300"
                    >
                      {camp.name}
                    </Link>
                    <p className="truncate text-xs text-slate-400">
                      Budget cap: {formatCurrency(camp.budget_cap_usd)} ·{' '}
                      {formatDateTime(camp.created_at)}
                    </p>
                  </div>
                  <StatusBadge status={camp.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Recent Workspace Activity</h2>
            {canViewAudit ? (
              <Link
                to="/audit"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:text-indigo-300"
              >
                Audit logs <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ) : null}
          </div>
          {!canViewAudit ? (
            <div className="flex flex-col items-center justify-center py-8 text-center">
              <ScrollText className="mb-2 h-6 w-6 text-slate-500" aria-hidden="true" />
              <p className="text-sm text-slate-400">
                Audit log viewing requires Approver, Admin, or Owner role.
              </p>
            </div>
          ) : auditQuery.isLoading ? (
            <TableSkeleton rows={3} />
          ) : auditQuery.isError ? (
            <ErrorAlert title="Failed to load recent activity" error={auditQuery.error} />
          ) : (auditQuery.data ?? []).length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-400">No audit entries recorded yet.</p>
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {(auditQuery.data ?? []).slice(0, 6).map((entry) => (
                <li key={entry.id} className="flex items-start justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-200">
                      {humanizeLabel(entry.action)}
                    </p>
                    <p className="truncate text-xs text-slate-400">
                      {humanizeLabel(entry.actor_type)} · {humanizeLabel(entry.target_type)}
                    </p>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-500">
                    {formatDateTime(entry.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}
