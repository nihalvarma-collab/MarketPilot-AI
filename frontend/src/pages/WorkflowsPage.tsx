import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { CheckSquare, Play, RefreshCw, Sparkles } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { CardSkeleton, EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input, Select, Textarea } from '../components/ui/FormControls'
import { Modal } from '../components/ui/Modal'
import {
  AGENT_CATALOG,
  BREWNEST_SEED_KEY,
  BREWNEST_SEO_SEED_KEY,
  hasPermission,
  SIMULATED_ACTION_PRESETS,
  WORKFLOW_INTENT_OPTIONS,
} from '../lib/constants'
import {
  createIdempotencyKey,
  formatDateTime,
  formatShortId,
  humanizeLabel,
} from '../lib/format'
import { approvalsApi, assetsApi, campaignsApi, llmApi, workflowsApi } from '../services/api'
import type { SimulatedActionType, WorkflowIntent, WorkflowRunResponse } from '../types/api'

const ACTIVE_RUN_STATUSES = new Set(['queued', 'running'])
const TERMINAL_RUN_STATUSES = new Set([
  'completed',
  'failed',
  'cancelled',
  'awaiting_approval',
])

const workflowSchema = z.object({
  campaign_id: z.string().min(1, 'Select a campaign'),
  workflow_intent: z.enum([
    'full_campaign',
    'seo_content_strategy',
    'strategy_only',
    'channel_preparation',
    'analytics_review',
  ]),
  campaign_goal: z.string().min(5, 'Describe the goal (at least 5 characters)').max(500),
  budget_usd: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid USD amount'),
  duration_weeks: z.coerce.number().int().min(1).max(52),
  target_audience_hint: z.string().max(300),
  include_copywriting: z.boolean(),
  seed_key: z.string().max(128),
})

const approvalReqSchema = z.object({
  preset_index: z.coerce.number().int().min(0).max(2),
  caption_or_subject: z.string().min(3, 'Enter simulated payload text').max(300),
  content_asset_id: z.string(),
  expires_in_hours: z.coerce.number().int().min(1).max(168),
})

export function WorkflowsPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const workspaceId = activeWorkspace?.id ?? ''
  const canRun = hasPermission(activeRole, 'run_campaigns')

  const initialCampaignId = searchParams.get('campaignId') ?? ''
  const [selectedRunId, setSelectedRunId] = useState<string>(searchParams.get('runId') ?? '')
  const [approvalModalOpen, setApprovalModalOpen] = useState(false)

  const llmStatusQuery = useQuery({
    queryKey: ['llm', 'status'],
    queryFn: llmApi.status,
    staleTime: 60_000,
    retry: 1,
  })

  const campaignsQuery = useQuery({
    queryKey: ['campaigns', workspaceId],
    queryFn: () => campaignsApi.list(workspaceId, { limit: 100 }),
    enabled: Boolean(workspaceId),
  })

  const runsQuery = useQuery({
    queryKey: ['workflows', workspaceId],
    queryFn: () => workflowsApi.list(workspaceId, { limit: 50 }),
    enabled: Boolean(workspaceId),
    refetchInterval: (query) => {
      const hasActive = (query.state.data ?? []).some(
        (r) => r.status === 'queued' || r.status === 'running',
      )
      return hasActive ? 2500 : false
    },
  })

  const selectedRunQuery = useQuery({
    queryKey: ['workflow', workspaceId, selectedRunId],
    queryFn: () => workflowsApi.get(workspaceId, selectedRunId),
    enabled: Boolean(workspaceId && selectedRunId),
    refetchInterval: (query) => {
      const st = query.state.data?.status
      return st === 'queued' || st === 'running' ? 2000 : false
    },
  })

  const agentRunsQuery = useQuery({
    queryKey: ['workflow', workspaceId, selectedRunId, 'agent-runs'],
    queryFn: () => workflowsApi.listAgentRuns(workspaceId, selectedRunId),
    enabled: Boolean(workspaceId && selectedRunId),
  })

  const outputsQuery = useQuery({
    queryKey: ['workflow', workspaceId, selectedRunId, 'outputs'],
    queryFn: () => workflowsApi.listOutputs(workspaceId, selectedRunId),
    enabled: Boolean(workspaceId && selectedRunId),
  })

  const selectedCampaignIdForAssets = selectedRunQuery.data?.campaign_id ?? ''
  const campaignAssetsQuery = useQuery({
    queryKey: ['assets', workspaceId, selectedCampaignIdForAssets],
    queryFn: () => assetsApi.listForCampaign(workspaceId, selectedCampaignIdForAssets, 50),
    enabled: Boolean(approvalModalOpen && workspaceId && selectedCampaignIdForAssets),
  })

  const prevRunStatusRef = useRef<{ runId: string; status: string } | null>(null)
  const selectedStatus = selectedRunQuery.data?.status

  // Automatically refetch agent runs, outputs, and history exactly once when the
  // currently selected run transitions from queued/running to a terminal status.
  useEffect(() => {
    if (!workspaceId || !selectedRunId || !selectedStatus) {
      return
    }
    const prev = prevRunStatusRef.current
    if (
      prev !== null &&
      prev.runId === selectedRunId &&
      ACTIVE_RUN_STATUSES.has(prev.status) &&
      TERMINAL_RUN_STATUSES.has(selectedStatus)
    ) {
      queryClient.invalidateQueries({
        queryKey: ['workflow', workspaceId, selectedRunId, 'agent-runs'],
      })
      queryClient.invalidateQueries({
        queryKey: ['workflow', workspaceId, selectedRunId, 'outputs'],
      })
      queryClient.invalidateQueries({
        queryKey: ['workflows', workspaceId],
      })
    }
    prevRunStatusRef.current = { runId: selectedRunId, status: selectedStatus }
  }, [queryClient, selectedRunId, selectedStatus, workspaceId])

  const form = useForm<z.infer<typeof workflowSchema>>({
    resolver: zodResolver(workflowSchema),
    defaultValues: {
      campaign_id: initialCampaignId,
      workflow_intent: 'full_campaign',
      campaign_goal: '',
      budget_usd: '500.00',
      duration_weeks: 4,
      target_audience_hint: '',
      include_copywriting: true,
      seed_key: BREWNEST_SEED_KEY,
    },
  })

  useEffect(() => {
    const camps = campaignsQuery.data ?? []
    if (!form.getValues('campaign_id') && camps.length > 0) {
      form.setValue('campaign_id', initialCampaignId || camps[0].id)
    }
  }, [campaignsQuery.data, form, initialCampaignId])

  useEffect(() => {
    if (!selectedRunId && (runsQuery.data ?? []).length > 0) {
      setSelectedRunId(runsQuery.data![0].id)
    }
  }, [runsQuery.data, selectedRunId])

  const startMutation = useMutation({
    mutationFn: (values: z.infer<typeof workflowSchema>) =>
      workflowsApi.start(
        workspaceId,
        values.campaign_id,
        {
          campaign_goal: values.campaign_goal,
          budget_usd: values.budget_usd,
          duration_weeks: values.duration_weeks,
          target_channels:
            values.workflow_intent === 'seo_content_strategy'
              ? ['blog_seo', 'email', 'instagram']
              : ['instagram', 'email', 'blog_seo', 'paid_search_sim'],
          target_audience_hint: values.target_audience_hint,
          include_copywriting: values.include_copywriting,
          workflow_intent: values.workflow_intent as WorkflowIntent,
          seed_key: values.seed_key.trim() || null,
        },
        createIdempotencyKey('ui-wf'),
      ),
    onSuccess: async (run) => {
      setSelectedRunId(run.id)
      setSearchParams({ runId: run.id })
      await queryClient.invalidateQueries({ queryKey: ['workflows', workspaceId] })
      toast.success('Workflow queued (202)', `Run ${formatShortId(run.id, 10)} scheduled.`)
    },
    onError: (err) => toast.error('Could not start workflow', (err as Error).message),
  })

  const approvalForm = useForm<z.infer<typeof approvalReqSchema>>({
    resolver: zodResolver(approvalReqSchema),
    defaultValues: {
      preset_index: 0,
      caption_or_subject: '',
      content_asset_id: '',
      expires_in_hours: 72,
    },
  })

  const requestApprovalMutation = useMutation({
    mutationFn: (values: z.infer<typeof approvalReqSchema>) => {
      const preset = SIMULATED_ACTION_PRESETS[values.preset_index]
      const payload =
        preset.action_type === 'email_send'
          ? { subject: values.caption_or_subject }
          : preset.action_type === 'analytics_event'
            ? { event: values.caption_or_subject }
            : { caption: values.caption_or_subject }
      return approvalsApi.create(
        workspaceId,
        selectedRunId,
        {
          action_type: preset.action_type as SimulatedActionType,
          tool_name: preset.tool_name,
          agent_id: preset.agent_id,
          payload,
          content_asset_id: values.content_asset_id || null,
          expires_in_hours: values.expires_in_hours,
        },
        createIdempotencyKey('ui-appr'),
      )
    },
    onSuccess: async (appr) => {
      setApprovalModalOpen(false)
      approvalForm.reset()
      await queryClient.invalidateQueries({ queryKey: ['workflows', workspaceId] })
      await queryClient.invalidateQueries({ queryKey: ['workflow', workspaceId, selectedRunId] })
      await queryClient.invalidateQueries({ queryKey: ['approvals', 'pending', workspaceId] })
      toast.success(
        'Approval requested',
        `Workflow paused for human review (${formatShortId(appr.id, 10)}).`,
      )
    },
    onError: (err) => toast.error('Could not request approval', (err as Error).message),
  })

  const applyBrewNestPreset = () => {
    form.setValue('workflow_intent', 'full_campaign')
    form.setValue(
      'campaign_goal',
      'Launch a 4-week summer campaign for BrewNest Cold Brew Starter Kit targeting remote workers',
    )
    form.setValue('budget_usd', '500.00')
    form.setValue('duration_weeks', 4)
    form.setValue('target_audience_hint', 'Remote workers replacing afternoon coffee-shop runs')
    form.setValue('include_copywriting', true)
    form.setValue('seed_key', BREWNEST_SEED_KEY)
  }

  const applyBrewNestSeoPreset = () => {
    form.setValue('workflow_intent', 'seo_content_strategy')
    form.setValue(
      'campaign_goal',
      'Build a 90-day SEO and blog content strategy for BrewNest Coffee home brewing guides',
    )
    form.setValue('budget_usd', '3000.00')
    form.setValue('duration_weeks', 12)
    form.setValue('target_audience_hint', 'Home brewers searching for simple cold-brew guides')
    form.setValue('include_copywriting', true)
    form.setValue('seed_key', BREWNEST_SEO_SEED_KEY)
  }

  const selectedIntentValue = form.watch('workflow_intent')
  const selectedIntentMeta = WORKFLOW_INTENT_OPTIONS.find((o) => o.value === selectedIntentValue)
  const approvalRequiredAgentIds = new Set(
    AGENT_CATALOG.filter((a) => a.requiresApproval).map((a) => a.agentId),
  )

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<Sparkles className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace to run AI workflows."
      />
    )
  }

  const selectedRun = selectedRunQuery.data
  const activeProvider = llmStatusQuery.data?.active_provider ?? 'mock'

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Workflow Center"
        description={
          activeProvider === 'gemini'
            ? 'Submit marketing goals to the LangGraph MasterOrchestrator using Gemini Mode (real LLM-generated responses) in Demo Mode (fictional business context; external actions disabled). Switch between Mock and Gemini in Settings.'
            : 'Submit marketing goals to the LangGraph MasterOrchestrator using Mock Mode (simulated deterministic outputs) in Demo Mode (fictional business context; external actions disabled). Switch between Mock and Gemini in Settings.'
        }
        badge={<DemoModeBadge compact />}
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              runsQuery.refetch()
              if (selectedRunId) {
                selectedRunQuery.refetch()
                agentRunsQuery.refetch()
                outputsQuery.refetch()
              }
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {/* Submit Workflow Form */}
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-white">Start New Marketing Workflow</h2>
            <p className="text-xs text-slate-400">
              Returns HTTP 202 and executes asynchronously with persistent PostgreSQL checkpointing.
            </p>
          </div>
          {canRun ? (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={applyBrewNestPreset}>
                BrewNest Launch ($500)
              </Button>
              <Button variant="secondary" size="sm" onClick={applyBrewNestSeoPreset}>
                BrewNest SEO 90d ($3,000)
              </Button>
            </div>
          ) : null}
        </div>

        {!canRun ? (
          <p className="text-sm text-amber-300">
            Starting workflows requires Marketer, Admin, or Owner role.
          </p>
        ) : (campaignsQuery.data ?? []).length === 0 && !campaignsQuery.isLoading ? (
          <p className="text-sm text-slate-400">
            Create a campaign first before launching an AI workflow.
          </p>
        ) : (
          <form
            onSubmit={form.handleSubmit((v) => startMutation.mutate(v))}
            className="grid gap-4 md:grid-cols-2"
          >
            <FieldLabel
              htmlFor="wf-campaign"
              label="Campaign"
              error={form.formState.errors.campaign_id?.message}
            >
              <Select id="wf-campaign" {...form.register('campaign_id')}>
                <option value="">Select campaign…</option>
                {(campaignsQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </FieldLabel>

            <div className="grid grid-cols-2 gap-3">
              <FieldLabel
                htmlFor="wf-budget"
                label="Budget (USD)"
                error={form.formState.errors.budget_usd?.message}
              >
                <Input id="wf-budget" {...form.register('budget_usd')} />
              </FieldLabel>
              <FieldLabel
                htmlFor="wf-weeks"
                label="Weeks"
                error={form.formState.errors.duration_weeks?.message}
              >
                <Input id="wf-weeks" type="number" {...form.register('duration_weeks')} />
              </FieldLabel>
            </div>

            <FieldLabel htmlFor="wf-intent" label="Workflow intent">
              <Select id="wf-intent" {...form.register('workflow_intent')}>
                {WORKFLOW_INTENT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </Select>
            </FieldLabel>

            {selectedIntentMeta ? (
              <p className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs leading-relaxed text-slate-300 md:col-span-2">
                <span className="font-medium text-indigo-300">Pipeline:</span>{' '}
                {selectedIntentMeta.description}
              </p>
            ) : null}

            <div className="md:col-span-2">
              <FieldLabel
                htmlFor="wf-goal"
                label="Campaign goal"
                error={form.formState.errors.campaign_goal?.message}
              >
                <Textarea
                  id="wf-goal"
                  placeholder="Describe the simulated marketing goal to plan and draft…"
                  {...form.register('campaign_goal')}
                />
              </FieldLabel>
            </div>

            <FieldLabel htmlFor="wf-audience" label="Target audience hint">
              <Input
                id="wf-audience"
                placeholder="Remote workers replacing afternoon cafe runs"
                {...form.register('target_audience_hint')}
              />
            </FieldLabel>

            <FieldLabel
              htmlFor="wf-seed"
              label="Mock fixture seed key"
              hint="Used in Mock Mode only"
            >
              <Input id="wf-seed" {...form.register('seed_key')} />
            </FieldLabel>

            <div className="flex flex-wrap items-center justify-between gap-4 md:col-span-2">
              <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-500"
                  {...form.register('include_copywriting')}
                />
                Include Content &amp; Copywriting drafts
              </label>
              <Button type="submit" isLoading={startMutation.isPending}>
                <Play className="h-4 w-4" aria-hidden="true" />
                Start Workflow
              </Button>
            </div>
          </form>
        )}
      </Card>

      {/* Execution History + Selected Run Inspector */}
      <div className="grid gap-6 xl:grid-cols-5">
        <div className="min-w-0 space-y-3 xl:col-span-2">
          <h2 className="text-base font-semibold text-white">Execution History</h2>
          {runsQuery.isError ? (
            <ErrorAlert
              title="Failed to load workflows"
              error={runsQuery.error}
              onRetry={() => runsQuery.refetch()}
            />
          ) : runsQuery.isLoading ? (
            <TableSkeleton rows={4} />
          ) : (
            <DataTable<WorkflowRunResponse>
              data={runsQuery.data ?? []}
              rowKey={(r) => r.id}
              onRowClick={(r) => {
                setSelectedRunId(r.id)
                setSearchParams({ runId: r.id })
              }}
              emptyMessage="No workflow runs yet."
              columns={[
                {
                  key: 'id',
                  header: 'Run',
                  render: (r) => (
                    <div>
                      <p className="font-mono text-xs text-white">{formatShortId(r.id, 10)}</p>
                      <p className="text-[11px] text-slate-400">
                        {formatDateTime(r.created_at)}
                      </p>
                    </div>
                  ),
                },
                {
                  key: 'status',
                  header: 'Status',
                  render: (r) => <StatusBadge status={r.status} />,
                },
              ]}
            />
          )}
        </div>

        <div className="min-w-0 space-y-4 xl:col-span-3">
          <h2 className="text-base font-semibold text-white">Workflow Details &amp; Outputs</h2>
          {!selectedRunId ? (
            <EmptyState
              icon={<Sparkles className="h-6 w-6" />}
              title="Select a workflow run"
              description="Choose a run from Execution History to inspect agent steps and outputs."
            />
          ) : selectedRunQuery.isLoading ? (
            <CardSkeleton lines={6} />
          ) : selectedRunQuery.isError || !selectedRun ? (
            <ErrorAlert title="Could not load workflow details" error={selectedRunQuery.error} />
          ) : (
            <>
              <Card className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="break-all font-mono text-xs text-slate-300">
                        {selectedRun.id}
                      </span>
                      <StatusBadge status={selectedRun.status} />
                      <Badge tone={selectedRun.llm_provider === 'gemini' ? 'blue' : 'violet'}>
                        {selectedRun.llm_provider === 'gemini'
                          ? 'LLM: Gemini (Real AI)'
                          : 'LLM: Mock (Simulated)'}
                      </Badge>
                      {selectedRun.is_simulated ? (
                        <Badge tone="amber">Demo Mode · External Actions Disabled</Badge>
                      ) : null}
                    </div>
                    <p className="mt-1 break-words text-xs text-slate-400">
                      Intent: {humanizeLabel(selectedRun.intent_type)} · Correlation:{' '}
                      <span className="break-all font-mono">{selectedRun.correlation_id}</span>
                    </p>
                    {selectedRun.llm_provider === 'gemini' && selectedRun.is_simulated ? (
                      <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                        LLM Provider: <strong className="text-blue-300">Gemini</strong> (real AI
                        generation) · Execution Environment: <strong>Demo Mode</strong> · Business
                        Data: <strong>Simulated Demo Data</strong> · External Actions:{' '}
                        <strong>Disabled</strong>
                      </p>
                    ) : null}
                    {selectedRun.checkpoint_thread_id ? (
                      <p className="mt-0.5 truncate font-mono text-[11px] text-slate-500">
                        Thread: {selectedRun.checkpoint_thread_id}
                      </p>
                    ) : null}
                  </div>
                  {canRun && selectedRun.status === 'completed' ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setApprovalModalOpen(true)}
                    >
                      <CheckSquare className="h-3.5 w-3.5" aria-hidden="true" />
                      Request Simulated Approval
                    </Button>
                  ) : null}
                </div>

                {selectedRun.error_message ? (
                  <div className="rounded-xl border border-rose-500/35 bg-rose-950/40 p-3 text-xs text-rose-200">
                    <strong>{selectedRun.error_code ?? 'ERROR'}:</strong>{' '}
                    {selectedRun.error_message}
                  </div>
                ) : null}

                <div>
                  <h3 className="mb-2 text-xs font-semibold tracking-wider text-slate-400 uppercase">
                    Agent Execution Trace
                  </h3>
                  {agentRunsQuery.isLoading ? (
                    <CardSkeleton lines={2} />
                  ) : (agentRunsQuery.data ?? []).length === 0 ? (
                    <p className="text-xs text-slate-400">No agent runs recorded yet.</p>
                  ) : (
                    <div className="space-y-2">
                      {(agentRunsQuery.data ?? []).map((ar) => (
                        <div
                          key={ar.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-white">
                              {humanizeLabel(ar.agent_id)}
                            </span>
                            <StatusBadge status={ar.status} />
                            {approvalRequiredAgentIds.has(ar.agent_id) ? (
                              <Badge tone="amber">Approval Required</Badge>
                            ) : null}
                            <span className="text-slate-500">v{ar.agent_version}</span>
                          </div>
                          <span className="font-mono text-slate-400">
                            {ar.input_tokens + ar.output_tokens} tok · {ar.latency_ms}ms · try #
                            {ar.attempt_number}
                          </span>
                          {ar.error_message ? (
                            <p className="w-full text-[11px] text-rose-300">
                              {ar.error_code ?? 'ERROR'}: {ar.error_message}
                            </p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </Card>

              <Card className="space-y-3">
                <h3 className="text-sm font-semibold text-white">Structured Agent Outputs</h3>
                {outputsQuery.isLoading ? (
                  <CardSkeleton lines={4} />
                ) : (outputsQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-slate-400">No agent outputs persisted yet.</p>
                ) : (
                  <div className="space-y-3">
                    {(outputsQuery.data ?? []).map((out) => (
                      <details
                        key={out.id}
                        className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                      >
                        <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-sm font-medium text-slate-100">
                          <span>{humanizeLabel(out.schema_version)}</span>
                          <div className="flex flex-wrap items-center gap-2">
                            {out.risk_flags.length > 0 ? (
                              <Badge tone="rose">{out.risk_flags.length} risk flag(s)</Badge>
                            ) : null}
                            {selectedRun.llm_provider === 'gemini' ? (
                              <>
                                <Badge tone="blue">Gemini Output</Badge>
                                {out.is_simulated ? (
                                  <Badge tone="violet">Demo Mode Context</Badge>
                                ) : null}
                              </>
                            ) : out.is_simulated ? (
                              <Badge tone="violet">Simulated Demo</Badge>
                            ) : null}
                            <Badge tone={out.is_valid ? 'emerald' : 'rose'}>
                              {out.is_valid ? 'Valid' : 'Invalid'}
                            </Badge>
                          </div>
                        </summary>
                        <pre className="mt-3 max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
                          {JSON.stringify(out.payload_json, null, 2)}
                        </pre>
                      </details>
                    ))}
                  </div>
                )}
              </Card>
            </>
          )}
        </div>
      </div>

      {/* Request Simulated Approval Modal */}
      <Modal
        open={approvalModalOpen}
        title="Request Human Approval (Simulated)"
        description="Pauses an approval workflow in PostgreSQL. No real social post or email is ever sent."
        onClose={() => setApprovalModalOpen(false)}
      >
        <form
          onSubmit={approvalForm.handleSubmit((v) => requestApprovalMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel htmlFor="ap-preset" label="Simulated action type">
            <Select id="ap-preset" {...approvalForm.register('preset_index')}>
              {SIMULATED_ACTION_PRESETS.map((p, idx) => (
                <option key={p.action_type} value={idx}>
                  {p.label} ({p.tool_name})
                </option>
              ))}
            </Select>
          </FieldLabel>

          <FieldLabel
            htmlFor="ap-text"
            label="Simulated caption / subject / event"
            error={approvalForm.formState.errors.caption_or_subject?.message}
          >
            <Textarea
              id="ap-text"
              placeholder="BrewNest Cold Brew Starter Kit launch post (simulated)"
              {...approvalForm.register('caption_or_subject')}
            />
          </FieldLabel>

          <div className="grid gap-4 sm:grid-cols-2">
            <FieldLabel htmlFor="ap-asset" label="Linked draft asset (optional)">
              <Select id="ap-asset" {...approvalForm.register('content_asset_id')}>
                <option value="">None</option>
                {(campaignAssetsQuery.data ?? [])
                  .filter((a) => a.status === 'draft')
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.title} (v{a.version})
                    </option>
                  ))}
              </Select>
            </FieldLabel>
            <FieldLabel
              htmlFor="ap-exp"
              label="Expires in (hours)"
              error={approvalForm.formState.errors.expires_in_hours?.message}
            >
              <Input id="ap-exp" type="number" {...approvalForm.register('expires_in_hours')} />
            </FieldLabel>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setApprovalModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={requestApprovalMutation.isPending}>
              Create Approval Request
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
