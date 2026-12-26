import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from '../app/AuthContext'
import { ToastProvider } from '../app/ToastContext'
import { AppRoutes } from '../routes/AppRoutes'
import * as api from '../services/api'
import * as apiClientMod from '../services/apiClient'
import { ApiClientError } from '../services/apiClient'

const mockMe = {
  user: {
    id: 'u-1',
    email: 'owner@example.com',
    full_name: 'Alex Owner',
    is_active: true,
  },
  memberships: [
    {
      organization_id: 'org-1',
      name: 'Northstar Org',
      slug: 'northstar-org',
      role: 'owner' as const,
      workspaces: [
        {
          id: 'ws-1',
          name: 'BrewNest Demo',
          workspace_mode: 'demo',
          kill_switch_active: false,
        },
      ],
    },
  ],
}

function renderAuthenticated(route: string) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('Core SaaS pages backend integration', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    vi.spyOn(apiClientMod, 'refreshAccessToken').mockResolvedValue('jwt-token')
    vi.spyOn(api.authApi, 'me').mockResolvedValue(mockMe)
    vi.spyOn(api.infraApi, 'health').mockResolvedValue({
      status: 'ok',
      app_name: 'MarketPilot AI',
      demo_mode: true,
      llm_provider: 'mock',
    })
    vi.spyOn(api.llmApi, 'status').mockResolvedValue({
      active_provider: 'mock',
      default_provider: 'mock',
      demo_mode: true,
      gemini_configured: true,
      gemini_model: 'gemini-3.5-flash-lite',
      gemini_timeout_seconds: 30,
      gemini_max_retries: 2,
      providers: [
        {
          name: 'mock',
          label: 'Mock Mode (Simulated Demo)',
          model_name: 'mock-deterministic-v1',
          configured: true,
          is_simulated: true,
          status: 'ready',
          details: 'Offline deterministic fixtures active.',
          quota_note: 'Unlimited local runs.',
          last_verified_at: null,
        },
        {
          name: 'gemini',
          label: 'Google Gemini Mode',
          model_name: 'gemini-3.5-flash-lite',
          configured: true,
          is_simulated: false,
          status: 'configured_unverified',
          details: 'API key configured on server, not verified yet.',
          quota_note: 'Subject to free-tier quotas.',
          last_verified_at: null,
        },
      ],
    })
  })

  it('creates a campaign and navigates to its detail page', async () => {
    const user = userEvent.setup()
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([])
    const createSpy = vi.spyOn(api.campaignsApi, 'create').mockResolvedValue({
      id: 'camp-99',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      name: 'Summer Launch',
      objective: 'Launch cold brew starter kit campaign',
      status: 'draft',
      is_simulated: true,
      budget_cap_usd: '500.00',
      created_by: 'u-1',
      created_at: '2026-12-25T10:00:00Z',
    })
    vi.spyOn(api.campaignsApi, 'get').mockResolvedValue({
      id: 'camp-99',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      name: 'Summer Launch',
      objective: 'Launch cold brew starter kit campaign',
      status: 'draft',
      is_simulated: true,
      budget_cap_usd: '500.00',
      created_by: 'u-1',
      created_at: '2026-12-25T10:00:00Z',
    })
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.assetsApi, 'listForCampaign').mockResolvedValue([])

    renderAuthenticated('/campaigns')
    await screen.findByRole('heading', { name: 'Campaigns' })
    await user.click(screen.getByRole('button', { name: 'New Campaign' }))

    const dialog = screen.getByRole('dialog', { name: 'Create Campaign' })
    await user.type(within(dialog).getByLabelText('Campaign name'), 'Summer Launch')
    await user.type(within(dialog).getByLabelText('Objective'), 'Launch cold brew starter kit campaign')
    await user.click(within(dialog).getByRole('button', { name: 'Create Campaign' }))

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith('ws-1', {
        name: 'Summer Launch',
        objective: 'Launch cold brew starter kit campaign',
        budget_cap_usd: '500.00',
      })
    })
    expect(await screen.findByRole('heading', { name: 'Summer Launch' })).toBeInTheDocument()
  })

  it('submits a workflow with idempotency key and renders agent output', async () => {
    const user = userEvent.setup()
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([
      {
        id: 'camp-1',
        organization_id: 'org-1',
        workspace_id: 'ws-1',
        name: 'BrewNest Camp',
        objective: 'Cold brew campaign',
        status: 'active',
        is_simulated: true,
        budget_cap_usd: '500.00',
        created_by: 'u-1',
        created_at: '2026-12-25T10:00:00Z',
      },
    ])
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([])
    const startSpy = vi.spyOn(api.workflowsApi, 'start').mockResolvedValue({
      id: 'wf-1',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      campaign_id: 'camp-1',
      intent_type: 'full_campaign_plan',
      status: 'completed',
      is_simulated: true,
      llm_provider: 'mock',
      total_cost_usd: '0.000000',
      correlation_id: 'req_wf1',
      idempotency_key: 'ui-wf-1',
      checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:workflow:wf-1',
      task_plan_json: {},
      error_code: null,
      error_message: null,
      created_at: '2026-12-25T10:00:00Z',
    })
    vi.spyOn(api.workflowsApi, 'get').mockResolvedValue({
      id: 'wf-1',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      campaign_id: 'camp-1',
      intent_type: 'full_campaign_plan',
      status: 'completed',
      is_simulated: true,
      llm_provider: 'mock',
      total_cost_usd: '0.000000',
      correlation_id: 'req_wf1',
      idempotency_key: 'ui-wf-1',
      checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:workflow:wf-1',
      task_plan_json: {},
      error_code: null,
      error_message: null,
      created_at: '2026-12-25T10:00:00Z',
    })
    vi.spyOn(api.workflowsApi, 'listAgentRuns').mockResolvedValue([
      {
        id: 'ar-1',
        workflow_run_id: 'wf-1',
        agent_id: 'market_research',
        agent_version: '1.0.0',
        status: 'completed',
        attempt_number: 1,
        input_tokens: 280,
        output_tokens: 392,
        latency_ms: 14,
        error_code: null,
        error_message: null,
        created_at: '2026-12-25T10:00:01Z',
      },
    ])
    vi.spyOn(api.workflowsApi, 'listOutputs').mockResolvedValue([
      {
        id: 'out-1',
        agent_run_id: 'ar-1',
        schema_version: 'market_research_v1',
        payload_json: { market_summary: '[SIMULATED DEMO DATA]' },
        input_artifact_ids: [],
        risk_flags: [],
        is_simulated: true,
        is_valid: true,
        created_at: '2026-12-25T10:00:01Z',
      },
    ])

    renderAuthenticated('/workflows')
    await screen.findByRole('heading', { name: 'AI Workflow Center' })
    await user.click(screen.getByRole('button', { name: 'BrewNest Launch ($500)' }))
    await user.click(screen.getByRole('button', { name: 'Start Workflow' }))

    await waitFor(() => expect(startSpy).toHaveBeenCalledTimes(1))
    expect(startSpy.mock.calls[0][3]).toMatch(/^ui-wf-/)
    expect(await screen.findByText('Market Research')).toBeInTheDocument()
    expect(await screen.findByText('Market Research V1')).toBeInTheDocument()
  })

  it('approves a pending action without sending decider_role', async () => {
    const user = userEvent.setup()
    const pending = {
      id: 'ap-1',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      workflow_run_id: 'wf-1',
      content_asset_id: null,
      checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:approval:ap-1',
      idempotency_key: 'ui-ap-1',
      action_type: 'social_post',
      status: 'pending',
      payload_sha256: 'a'.repeat(64),
      requested_by_user_id: 'u-1',
      decided_by_user_id: null,
      decision_notes: null,
      is_simulated: true,
      expires_at: '2026-12-28T10:00:00Z',
      decided_at: null,
      created_at: '2026-12-25T10:00:00Z',
    }
    vi.spyOn(api.approvalsApi, 'listPending').mockResolvedValue([pending])
    const decideSpy = vi.spyOn(api.approvalsApi, 'decide').mockResolvedValue({
      approval: { ...pending, status: 'approved' },
      flow_status: 'executed_simulated',
      is_simulated: true,
      external_network_called: false,
    })

    renderAuthenticated('/approvals')
    await screen.findByRole('heading', { name: 'Approval Center' })
    await user.click(await screen.findByRole('button', { name: 'Review' }))
    await user.type(screen.getByLabelText('Reviewer notes (optional)'), 'Looks good')
    await user.click(screen.getByRole('button', { name: 'Approve (Simulated)' }))

    await waitFor(() => expect(decideSpy).toHaveBeenCalledTimes(1))
    const payload = decideSpy.mock.calls[0][2]
    expect(payload).toEqual({
      decision: 'approved',
      expected_payload_sha256: 'a'.repeat(64),
      notes: 'Looks good',
    })
    expect('decider_role' in payload).toBe(false)
    expect(await screen.findByText('Executed Simulated')).toBeInTheDocument()
  })

  it('shows all 10 active agents from backend registry and surfaces API errors cleanly', async () => {
    vi.spyOn(api.agentsApi, 'list').mockResolvedValue([
      {
        agent_id: 'market_research',
        display_name: 'Market Research',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['read_demo_fixtures'],
        requires_approval_for_outputs: false,
        phase_note: 'Active',
      },
      {
        agent_id: 'audience_persona',
        display_name: 'Audience & Persona',
        version: '1.0.0',
        status: 'active',
        allowed_tools: [],
        requires_approval_for_outputs: false,
        phase_note: 'Phase 8A active',
      },
      {
        agent_id: 'seo_keyword',
        display_name: 'SEO & Keyword',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['read_demo_fixtures'],
        requires_approval_for_outputs: false,
        phase_note: 'Phase 8A active',
      },
      {
        agent_id: 'campaign_strategy',
        display_name: 'Campaign Strategy',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['budget_calculator'],
        requires_approval_for_outputs: false,
        phase_note: 'Active',
      },
      {
        agent_id: 'content_copywriting',
        display_name: 'Content & Copywriting',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['brand_safety_check', 'sim_record_draft'],
        requires_approval_for_outputs: true,
        phase_note: 'Active',
      },
      {
        agent_id: 'creative_direction',
        display_name: 'Creative Direction',
        version: '1.0.0',
        status: 'active',
        allowed_tools: [],
        requires_approval_for_outputs: true,
        phase_note: 'Phase 8B active',
      },
      {
        agent_id: 'social_media',
        display_name: 'Social Media',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['sim_publish_social'],
        requires_approval_for_outputs: true,
        phase_note: 'Phase 8B active',
      },
      {
        agent_id: 'email_marketing',
        display_name: 'Email Marketing',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['sim_send_email'],
        requires_approval_for_outputs: true,
        phase_note: 'Phase 8B active',
      },
      {
        agent_id: 'brand_safety',
        display_name: 'Brand Safety & Compliance',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['brand_safety_check'],
        requires_approval_for_outputs: false,
        phase_note: 'Phase 8C active',
      },
      {
        agent_id: 'analytics_optimization',
        display_name: 'Analytics & Optimization',
        version: '1.0.0',
        status: 'active',
        allowed_tools: ['sim_record_analytics'],
        requires_approval_for_outputs: false,
        phase_note: 'Phase 8C active',
      },
    ])
    vi.spyOn(api.workflowsApi, 'list').mockRejectedValue(
      new ApiClientError({
        status: 503,
        code: 'KILL_SWITCH_ACTIVE',
        message: 'Backend unavailable for test.',
        correlationId: 'req_err1',
      }),
    )

    renderAuthenticated('/agents')
    expect(await screen.findByText('Active Backend Agents (10)')).toBeInTheDocument()
    expect(screen.queryByText(/Planned Registry Agents/)).not.toBeInTheDocument()
    expect(await screen.findByText('Audience & Persona')).toBeInTheDocument()
    expect(await screen.findByText('Brand Safety & Compliance')).toBeInTheDocument()
    expect(await screen.findByText('Backend unavailable for test.')).toBeInTheDocument()
    expect(screen.getByText(/req_err1/)).toBeInTheDocument()
  })

  it('shows Checking state instead of Error and em-dash instead of $0.00 on Settings while loading', async () => {
    let resolveReady:
      | ((val: { status: string; database: string; checkpointer?: string }) => void)
      | undefined
    let healthRejected = false
    let rejectHealth: ((err: unknown) => void) | undefined
    const healthErr = new ApiClientError({
      status: 503,
      code: 'HEALTH_FAILED',
      message: 'Health endpoint unavailable.',
    })
    // AppLayout sets retry: 1 on ['infra', 'health']; keep retries rejecting after trigger.
    vi.spyOn(api.infraApi, 'health').mockImplementation(() => {
      if (healthRejected) return Promise.reject(healthErr)
      return new Promise((_resolve, reject) => {
        rejectHealth = reject
      })
    })
    vi.spyOn(api.infraApi, 'ready').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveReady = resolve
        }),
    )
    vi.spyOn(api.organizationsApi, 'get').mockImplementation(() => new Promise(() => {}))
    vi.spyOn(api.workspacesApi, 'get').mockImplementation(() => new Promise(() => {}))
    vi.spyOn(api.llmApi, 'status').mockImplementation(() => new Promise(() => {}))

    renderAuthenticated('/settings')
    expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument()
    expect(screen.getAllByText('Checking…')).toHaveLength(3)
    expect(screen.queryByText('Error')).not.toBeInTheDocument()
    expect(screen.queryByText('$0.00')).not.toBeInTheDocument()

    resolveReady?.({ status: 'ready', database: 'ok', checkpointer: 'ok' })
    expect(await screen.findByText('Ready')).toBeInTheDocument()

    healthRejected = true
    rejectHealth?.(healthErr)
    expect(await screen.findByText('Error')).toBeInTheDocument()
  })

  it('supports dual LLM provider verification and switching on Settings without key inputs', async () => {
    const user = userEvent.setup()
    vi.spyOn(api.infraApi, 'ready').mockResolvedValue({
      status: 'ready',
      database: 'ok',
      checkpointer: 'ok',
    })
    vi.spyOn(api.organizationsApi, 'get').mockResolvedValue({
      id: 'org-1',
      name: 'Northstar Org',
      slug: 'northstar-org',
      plan_tier: 'demo',
      global_paused: false,
      created_at: '2026-12-25T10:00:00Z',
    })
    vi.spyOn(api.workspacesApi, 'get').mockResolvedValue({
      id: 'ws-1',
      organization_id: 'org-1',
      name: 'BrewNest Demo',
      workspace_mode: 'demo',
      monthly_budget_cap_usd: '5000.00',
      max_agent_steps_per_run: 25,
      kill_switch_active: false,
      created_at: '2026-12-25T10:00:00Z',
    })
    const verifySpy = vi.spyOn(api.llmApi, 'verify').mockResolvedValue({
      active_provider: 'mock',
      default_provider: 'mock',
      demo_mode: true,
      gemini_configured: true,
      gemini_model: 'gemini-3.5-flash-lite',
      gemini_timeout_seconds: 30,
      gemini_max_retries: 2,
      providers: [
        {
          name: 'mock',
          label: 'Mock Mode (Simulated Demo)',
          model_name: 'mock-deterministic-v1',
          configured: true,
          is_simulated: true,
          status: 'ready',
          details: 'Offline deterministic fixtures active.',
          quota_note: 'Unlimited local runs.',
          last_verified_at: null,
        },
        {
          name: 'gemini',
          label: 'Google Gemini Mode',
          model_name: 'gemini-3.5-flash-lite',
          configured: true,
          is_simulated: false,
          status: 'connected',
          details: 'Gemini model verified via metadata probe.',
          quota_note: 'Subject to free-tier quotas.',
          last_verified_at: '2026-12-26T10:00:00Z',
        },
      ],
    })
    const selectSpy = vi.spyOn(api.llmApi, 'selectProvider').mockResolvedValue({
      active_provider: 'gemini',
      default_provider: 'mock',
      demo_mode: true,
      gemini_configured: true,
      gemini_model: 'gemini-3.5-flash-lite',
      gemini_timeout_seconds: 30,
      gemini_max_retries: 2,
      providers: [
        {
          name: 'mock',
          label: 'Mock Mode (Simulated Demo)',
          model_name: 'mock-deterministic-v1',
          configured: true,
          is_simulated: true,
          status: 'ready',
          details: 'Offline deterministic fixtures active.',
          quota_note: 'Unlimited local runs.',
          last_verified_at: null,
        },
        {
          name: 'gemini',
          label: 'Google Gemini Mode',
          model_name: 'gemini-3.5-flash-lite',
          configured: true,
          is_simulated: false,
          status: 'connected',
          details: 'Gemini model verified via metadata probe.',
          quota_note: 'Subject to free-tier quotas.',
          last_verified_at: '2026-12-26T10:00:00Z',
        },
      ],
    })

    renderAuthenticated('/settings')
    expect(await screen.findByText('Configured (Unverified)')).toBeInTheDocument()
    expect(screen.queryByPlaceholderText(/AIza/i)).not.toBeInTheDocument()
    expect(document.querySelector('input[type="password"]')).toBeNull()

    await user.click(screen.getByRole('button', { name: /Verify Gemini Availability/i }))
    await waitFor(() => expect(verifySpy).toHaveBeenCalledWith('gemini'))
    expect(await screen.findByText('Verified Available')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Switch to Gemini Mode/i }))
    await waitFor(() => expect(selectSpy).toHaveBeenCalledWith('gemini'))
    expect(await screen.findByText(/Active: Gemini Mode/)).toBeInTheDocument()
  })

  it('shows loading hint for agent runs on Dashboard and renders mobile drawer close button only when open', async () => {
    const user = userEvent.setup()
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([
      {
        id: 'wf-load-1',
        organization_id: 'org-1',
        workspace_id: 'ws-1',
        campaign_id: 'camp-1',
        intent_type: 'full_campaign_plan',
        status: 'completed',
        is_simulated: true,
        llm_provider: 'mock',
        total_cost_usd: '0.000000',
        correlation_id: 'req_1',
        idempotency_key: 'idem_1',
        checkpoint_thread_id: null,
        task_plan_json: {},
        error_code: null,
        error_message: null,
        created_at: '2026-12-25T10:00:00Z',
      },
    ])
    vi.spyOn(api.approvalsApi, 'listPending').mockResolvedValue([])
    vi.spyOn(api.auditApi, 'list').mockResolvedValue([])
    vi.spyOn(api.workflowsApi, 'listAgentRuns').mockImplementation(() => new Promise(() => {}))

    renderAuthenticated('/')
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(await screen.findByText('Loading recent agent runs…')).toBeInTheDocument()
    expect(screen.queryByText(/0 completed · 0 simulated tokens/)).not.toBeInTheDocument()

    // Desktop sidebar no longer mounts a hidden duplicate Close button.
    expect(screen.queryByRole('button', { name: 'Close navigation menu' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Open navigation menu' }))
    const closeBtn = await screen.findByRole('button', { name: 'Close navigation menu' })
    expect(closeBtn.className).toContain('h-11')
    expect(closeBtn.className).toContain('w-11')
    await user.click(closeBtn)
    expect(screen.queryByRole('button', { name: 'Close navigation menu' })).not.toBeInTheDocument()
  })

  it('auto-refetches agent runs and outputs once when a running workflow completes', async () => {
    const baseRun = {
      id: 'wf-auto-1',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      campaign_id: 'camp-1',
      intent_type: 'full_campaign',
      is_simulated: true,
      llm_provider: 'gemini',
      total_cost_usd: '0.000000',
      correlation_id: 'req_auto1',
      idempotency_key: 'idem_auto1',
      checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:workflow:wf-auto-1',
      task_plan_json: {},
      error_code: null,
      error_message: null,
      created_at: '2026-12-26T10:00:00Z',
    }
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([{ ...baseRun, status: 'running' }])
    let getCount = 0
    vi.spyOn(api.workflowsApi, 'get').mockImplementation(async () => {
      getCount += 1
      return { ...baseRun, status: getCount >= 2 ? 'completed' : 'running' }
    })
    let runsCalls = 0
    const runsSpy = vi.spyOn(api.workflowsApi, 'listAgentRuns').mockImplementation(async () => {
      runsCalls += 1
      return runsCalls >= 2
        ? [
            {
              id: 'ar-auto-1',
              workflow_run_id: 'wf-auto-1',
              agent_id: 'market_research',
              agent_version: '1.0.0',
              status: 'completed',
              attempt_number: 1,
              input_tokens: 100,
              output_tokens: 120,
              latency_ms: 900,
              error_code: null,
              error_message: null,
              created_at: '2026-12-26T10:00:05Z',
            },
          ]
        : []
    })
    let outCalls = 0
    const outSpy = vi.spyOn(api.workflowsApi, 'listOutputs').mockImplementation(async () => {
      outCalls += 1
      return outCalls >= 2
        ? [
            {
              id: 'out-auto-1',
              agent_run_id: 'ar-auto-1',
              schema_version: 'market_research_v1',
              payload_json: { data_origin: 'simulated_demo' },
              input_artifact_ids: [],
              risk_flags: [],
              is_simulated: true,
              is_valid: true,
              created_at: '2026-12-26T10:00:05Z',
            },
          ]
        : []
    })
    vi.spyOn(api.llmApi, 'status').mockResolvedValue({
      active_provider: 'gemini',
      default_provider: 'mock',
      demo_mode: true,
      gemini_configured: true,
      gemini_model: 'gemini-3.5-flash-lite',
      gemini_timeout_seconds: 30,
      gemini_max_retries: 0,
      providers: [
        {
          name: 'mock',
          label: 'Mock Mode (Simulated Demo)',
          model_name: 'mock-deterministic-v1',
          configured: true,
          is_simulated: true,
          status: 'ready',
          details: 'Offline deterministic fixtures.',
          quota_note: 'Unlimited.',
          last_verified_at: null,
        },
        {
          name: 'gemini',
          label: 'Google Gemini Mode',
          model_name: 'gemini-3.5-flash-lite',
          configured: true,
          is_simulated: false,
          status: 'connected',
          details: 'Verified.',
          quota_note: 'Free-tier quotas.',
          last_verified_at: '2026-12-26T10:00:00Z',
        },
      ],
    })

    renderAuthenticated('/workflows?runId=wf-auto-1')
    expect(await screen.findByText('No agent runs recorded yet.')).toBeInTheDocument()
    expect(await screen.findByText('LLM: Gemini (Real AI)')).toBeInTheDocument()
    expect(await screen.findByText('Demo Mode · External Actions Disabled')).toBeInTheDocument()
    expect(await screen.findByText(/Gemini Mode \(real LLM-generated responses\)/i)).toBeInTheDocument()
    expect(screen.queryByText(/using MockLLMProvider/i)).not.toBeInTheDocument()

    // Wait for the 2s polling tick to observe completed status and auto-refetch trace/outputs.
    expect(await screen.findByText('Market Research', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(await screen.findByText('Gemini Output', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(await screen.findByText('Demo Mode Context')).toBeInTheDocument()
    expect(runsSpy).toHaveBeenCalledTimes(2)
    expect(outSpy).toHaveBeenCalledTimes(2)
  })

  it('displays accurate Mock Mode labels on Settings and Workflows without Gemini claims', async () => {
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([
      {
        id: 'wf-mock-1',
        organization_id: 'org-1',
        workspace_id: 'ws-1',
        campaign_id: 'camp-1',
        intent_type: 'full_campaign',
        status: 'completed',
        is_simulated: true,
        llm_provider: 'mock',
        total_cost_usd: '0.000000',
        correlation_id: 'req_mock1',
        idempotency_key: 'idem_mock1',
        checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:workflow:wf-mock-1',
        task_plan_json: {},
        error_code: null,
        error_message: null,
        created_at: '2026-12-26T10:00:00Z',
      },
    ])
    vi.spyOn(api.workflowsApi, 'get').mockResolvedValue({
      id: 'wf-mock-1',
      organization_id: 'org-1',
      workspace_id: 'ws-1',
      campaign_id: 'camp-1',
      intent_type: 'full_campaign',
      status: 'completed',
      is_simulated: true,
      llm_provider: 'mock',
      total_cost_usd: '0.000000',
      correlation_id: 'req_mock1',
      idempotency_key: 'idem_mock1',
      checkpoint_thread_id: 'mp:org:org-1:ws:ws-1:workflow:wf-mock-1',
      task_plan_json: {},
      error_code: null,
      error_message: null,
      created_at: '2026-12-26T10:00:00Z',
    })
    const runsSpy = vi.spyOn(api.workflowsApi, 'listAgentRuns').mockResolvedValue([])
    const outSpy = vi.spyOn(api.workflowsApi, 'listOutputs').mockResolvedValue([
      {
        id: 'out-mock-1',
        agent_run_id: 'ar-mock-1',
        schema_version: 'market_research_v1',
        payload_json: {},
        input_artifact_ids: [],
        risk_flags: [],
        is_simulated: true,
        is_valid: true,
        created_at: '2026-12-26T10:00:05Z',
      },
    ])

    renderAuthenticated('/workflows?runId=wf-mock-1')
    expect(await screen.findByText('LLM: Mock (Simulated)')).toBeInTheDocument()
    expect(await screen.findByText('Simulated Demo')).toBeInTheDocument()
    expect(screen.queryByText('Gemini Output')).not.toBeInTheDocument()
    // Already-completed historical run triggers only the initial fetch (no extra invalidations).
    expect(runsSpy).toHaveBeenCalledTimes(1)
    expect(outSpy).toHaveBeenCalledTimes(1)
  })
})
