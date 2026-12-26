import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bot } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useAuth } from '../app/AuthContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Card, PageHeader } from '../components/ui/Card'
import { CardSkeleton, EmptyState, ErrorAlert } from '../components/ui/Feedback'
import { AGENT_CATALOG } from '../lib/constants'
import { formatDateTime } from '../lib/format'
import { agentsApi, workflowsApi } from '../services/api'
import type { AgentOutputResponse, AgentRunResponse } from '../types/api'

interface AgentAggregate {
  agentId: string
  runs: AgentRunResponse[]
  outputs: AgentOutputResponse[]
  completed: number
  failed: number
  totalTokens: number
  avgLatencyMs: number
}

export function AgentsPage() {
  const { activeWorkspace } = useAuth()
  const workspaceId = activeWorkspace?.id ?? ''

  const catalogQuery = useQuery({
    queryKey: ['agents', 'catalog'],
    queryFn: () => agentsApi.list(),
    staleTime: 60_000,
  })

  const workflowsQuery = useQuery({
    queryKey: ['workflows', workspaceId],
    queryFn: () => workflowsApi.list(workspaceId, { limit: 20 }),
    enabled: Boolean(workspaceId),
  })

  const workflowIds = useMemo(
    () => (workflowsQuery.data ?? []).map((w) => w.id),
    [workflowsQuery.data],
  )

  const telemetryQuery = useQuery({
    queryKey: ['agents', 'telemetry', workspaceId, workflowIds],
    queryFn: async () => {
      const pairs = await Promise.all(
        workflowIds.map(async (wfId) => {
          const [runs, outputs] = await Promise.all([
            workflowsApi.listAgentRuns(workspaceId, wfId),
            workflowsApi.listOutputs(workspaceId, wfId),
          ])
          return { runs, outputs }
        }),
      )
      return {
        runs: pairs.flatMap((p) => p.runs),
        outputs: pairs.flatMap((p) => p.outputs),
      }
    },
    enabled: Boolean(workspaceId) && workflowIds.length > 0,
  })

  const statsByAgent = useMemo(() => {
    const map = new Map<string, AgentAggregate>()
    const runs = telemetryQuery.data?.runs ?? []
    const outputs = telemetryQuery.data?.outputs ?? []
    const runIdToAgent = new Map<string, string>()

    for (const r of runs) {
      runIdToAgent.set(r.id, r.agent_id)
      const entry = map.get(r.agent_id) ?? {
        agentId: r.agent_id,
        runs: [],
        outputs: [],
        completed: 0,
        failed: 0,
        totalTokens: 0,
        avgLatencyMs: 0,
      }
      entry.runs.push(r)
      if (r.status === 'completed') entry.completed += 1
      if (r.status === 'failed') entry.failed += 1
      entry.totalTokens += r.input_tokens + r.output_tokens
      map.set(r.agent_id, entry)
    }

    for (const o of outputs) {
      const agentId = runIdToAgent.get(o.agent_run_id)
      if (agentId && map.has(agentId)) {
        map.get(agentId)!.outputs.push(o)
      }
    }

    for (const entry of map.values()) {
      const totalLatency = entry.runs.reduce((s, r) => s + r.latency_ms, 0)
      entry.avgLatencyMs = entry.runs.length > 0 ? Math.round(totalLatency / entry.runs.length) : 0
    }
    return map
  }, [telemetryQuery.data])

  const mergedCatalog = useMemo(() => {
    const descriptionById = new Map(AGENT_CATALOG.map((a) => [a.agentId, a.description]))
    const apiAgents = catalogQuery.data
    if (apiAgents && apiAgents.length > 0) {
      return apiAgents.map((item) => ({
        agentId: item.agent_id,
        displayName: item.display_name,
        status: item.status,
        description: descriptionById.get(item.agent_id) ?? item.phase_note,
        allowedTools: item.allowed_tools,
        requiresApproval: item.requires_approval_for_outputs,
        phaseNote: item.phase_note,
      }))
    }
    return AGENT_CATALOG
  }, [catalogQuery.data])

  const activeAgents = mergedCatalog.filter((a) => a.status === 'active')
  const plannedAgents = mergedCatalog.filter((a) => a.status === 'planned')

  const chartData = activeAgents.map((a) => {
    const st = statsByAgent.get(a.agentId)
    return {
      name: a.displayName,
      tokens: st?.totalTokens ?? 0,
      runs: st?.runs.length ?? 0,
    }
  })

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<Bot className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace to inspect agent runs and outputs."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Agent Monitoring"
        description={`Live run status and outputs aggregated across your workspace workflows. Synced with backend AgentRegistry (${activeAgents.length} active, ${plannedAgents.length} planned).`}
        badge={<DemoModeBadge compact />}
      />

      {workflowsQuery.isError || telemetryQuery.isError || catalogQuery.isError ? (
        <ErrorAlert
          title="Could not load some agent data"
          error={workflowsQuery.error ?? telemetryQuery.error ?? catalogQuery.error}
          onRetry={() => {
            catalogQuery.refetch()
            workflowsQuery.refetch()
            telemetryQuery.refetch()
          }}
        />
      ) : null}

      {/* Real Token Chart */}
      {chartData.some((d) => d.tokens > 0) ? (
        <Card>
          <h2 className="mb-1 text-sm font-semibold text-white">
            Simulated Token Usage by Active Agent
          </h2>
          <p className="mb-4 text-xs text-slate-400">
            Summed from real agent_runs records (up to 20 most recent workspace workflows).
          </p>
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 12, right: 20, left: 20, bottom: 72 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="name"
                  stroke="#94a3b8"
                  fontSize={10}
                  angle={-30}
                  textAnchor="end"
                  interval={0}
                  height={68}
                  dy={4}
                />
                <YAxis stroke="#94a3b8" fontSize={12} width={44} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    border: '1px solid #334155',
                    borderRadius: '0.75rem',
                    color: '#f8fafc',
                  }}
                />
                <Bar dataKey="tokens" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      ) : null}

      {/* Active Agents */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">
          Active Backend Agents ({activeAgents.length})
        </h2>
        {workflowsQuery.isLoading || telemetryQuery.isLoading ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            <CardSkeleton lines={4} />
            <CardSkeleton lines={4} />
            <CardSkeleton lines={4} />
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {activeAgents.map((agent) => {
              const st = statsByAgent.get(agent.agentId)
              const latestOutput = st?.outputs[st.outputs.length - 1]
              return (
                <Card key={agent.agentId} className="flex flex-col gap-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-base font-semibold text-white">{agent.displayName}</h3>
                      <StatusBadge status="active" />
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{agent.description}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <Badge tone="violet">Simulated Demo</Badge>
                      {agent.allowedTools.map((t) => (
                        <Badge key={t} tone="neutral">
                          {t}
                        </Badge>
                      ))}
                      {agent.requiresApproval ? (
                        <Badge tone="amber">Approval Required</Badge>
                      ) : null}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                    <div>
                      <span className="text-slate-500">Runs</span>
                      <p className="font-semibold text-white">{st?.runs.length ?? 0}</p>
                    </div>
                    <div>
                      <span className="text-slate-500">Completed / Failed</span>
                      <p className="font-semibold text-white">
                        {st?.completed ?? 0} / {st?.failed ?? 0}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-500">Total Tokens</span>
                      <p className="font-semibold text-white">
                        {(st?.totalTokens ?? 0).toLocaleString()}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-500">Avg Latency</span>
                      <p className="font-semibold text-white">{st?.avgLatencyMs ?? 0} ms</p>
                    </div>
                  </div>

                  {latestOutput ? (
                    <details className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5 text-xs">
                      <summary className="flex cursor-pointer items-center justify-between gap-2 font-medium text-indigo-300">
                        <span>Latest Output ({formatDateTime(latestOutput.created_at)})</span>
                        {latestOutput.risk_flags.length > 0 ? (
                          <Badge tone="rose">{latestOutput.risk_flags.length} flag(s)</Badge>
                        ) : null}
                      </summary>
                      <pre className="mt-2 max-h-48 overflow-auto font-mono text-[11px] text-slate-300">
                        {JSON.stringify(latestOutput.payload_json, null, 2)}
                      </pre>
                    </details>
                  ) : (
                    <p className="text-xs text-slate-500">
                      No persisted outputs yet — launch a workflow to populate real agent output.
                    </p>
                  )}
                </Card>
              )
            })}
          </div>
        )}
      </section>

      {/* Planned Agents (only shown when backend reports any planned agents) */}
      {plannedAgents.length > 0 ? (
        <section className="space-y-3">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Planned Registry Agents ({plannedAgents.length})
            </h2>
            <p className="text-xs text-slate-400">
              Defined as metadata in backend <code>agents/registry.py</code> only — not implemented
              for execution yet.
            </p>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {plannedAgents.map((agent) => (
              <Card key={agent.agentId} className="opacity-85">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-200">{agent.displayName}</h3>
                  <Badge tone="violet">Planned</Badge>
                </div>
                <p className="mt-1.5 text-xs text-slate-400">{agent.description}</p>
                <p className="mt-3 text-[11px] text-slate-500">{agent.phaseNote}</p>
              </Card>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  )
}
