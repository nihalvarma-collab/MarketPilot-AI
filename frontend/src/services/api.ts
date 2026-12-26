import type {
  AgentCatalogItemResponse,
  AgentOutputResponse,
  AgentRunResponse,
  ApprovalCreateRequest,
  ApprovalDecisionRequest,
  ApprovalDecisionResponse,
  ApprovalResponse,
  AuditLogResponse,
  AuthResponse,
  BusinessProfileResponse,
  BusinessProfileUpsertRequest,
  CampaignCreateRequest,
  CampaignResponse,
  CampaignUpdateRequest,
  ContentAssetResponse,
  ContentAssetVersionRequest,
  HealthResponse,
  LLMProviderName,
  LLMProvidersStatusResponse,
  LoginRequest,
  MemberAddRequest,
  MemberRoleUpdateRequest,
  MembershipResponse,
  MeResponse,
  OrganizationCreateRequest,
  OrganizationResponse,
  OrganizationUpdateRequest,
  ReadyResponse,
  RegisterRequest,
  WorkflowRunResponse,
  WorkflowStartRequest,
  WorkspaceCreateRequest,
  WorkspaceLimitsUpdateRequest,
  WorkspaceResponse,
} from '../types/api'
import { apiClient, ApiClientError } from './apiClient'

export const agentsApi = {
  async list(): Promise<AgentCatalogItemResponse[]> {
    const { data } = await apiClient.get<AgentCatalogItemResponse[]>('/api/v1/agents')
    return data
  },
}

export const llmApi = {
  async status(): Promise<LLMProvidersStatusResponse> {
    const { data } = await apiClient.get<LLMProvidersStatusResponse>('/api/v1/llm/status')
    return data
  },
  async selectProvider(provider: LLMProviderName): Promise<LLMProvidersStatusResponse> {
    const { data } = await apiClient.patch<LLMProvidersStatusResponse>('/api/v1/llm/provider', {
      provider,
    })
    return data
  },
  async verify(provider?: LLMProviderName): Promise<LLMProvidersStatusResponse> {
    const { data } = await apiClient.post<LLMProvidersStatusResponse>(
      '/api/v1/llm/verify',
      provider ? { provider } : {},
    )
    return data
  },
}

export const infraApi = {
  async health(): Promise<HealthResponse> {
    const { data } = await apiClient.get<HealthResponse>('/health')
    return data
  },
  async ready(): Promise<ReadyResponse> {
    const { data } = await apiClient.get<ReadyResponse>('/ready')
    return data
  },
}

export const authApi = {
  async register(payload: RegisterRequest): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>('/api/v1/auth/register', payload)
    return data
  },
  async login(payload: LoginRequest): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>('/api/v1/auth/login', payload)
    return data
  },
  async logout(): Promise<void> {
    await apiClient.post('/api/v1/auth/logout')
  },
  async me(): Promise<MeResponse> {
    const { data } = await apiClient.get<MeResponse>('/api/v1/auth/me')
    return data
  },
}

export const organizationsApi = {
  async list(): Promise<OrganizationResponse[]> {
    const { data } = await apiClient.get<OrganizationResponse[]>('/api/v1/organizations')
    return data
  },
  async create(payload: OrganizationCreateRequest): Promise<OrganizationResponse> {
    const { data } = await apiClient.post<OrganizationResponse>('/api/v1/organizations', payload)
    return data
  },
  async get(orgId: string): Promise<OrganizationResponse> {
    const { data } = await apiClient.get<OrganizationResponse>(`/api/v1/organizations/${orgId}`)
    return data
  },
  async update(orgId: string, payload: OrganizationUpdateRequest): Promise<OrganizationResponse> {
    const { data } = await apiClient.patch<OrganizationResponse>(
      `/api/v1/organizations/${orgId}`,
      payload,
    )
    return data
  },
  async listMembers(orgId: string): Promise<MembershipResponse[]> {
    const { data } = await apiClient.get<MembershipResponse[]>(
      `/api/v1/organizations/${orgId}/members`,
    )
    return data
  },
  async addMember(orgId: string, payload: MemberAddRequest): Promise<MembershipResponse> {
    const { data } = await apiClient.post<MembershipResponse>(
      `/api/v1/organizations/${orgId}/members`,
      payload,
    )
    return data
  },
  async updateMemberRole(
    orgId: string,
    membershipId: string,
    payload: MemberRoleUpdateRequest,
  ): Promise<MembershipResponse> {
    const { data } = await apiClient.patch<MembershipResponse>(
      `/api/v1/organizations/${orgId}/members/${membershipId}`,
      payload,
    )
    return data
  },
}

export const workspacesApi = {
  async listForOrg(orgId: string): Promise<WorkspaceResponse[]> {
    const { data } = await apiClient.get<WorkspaceResponse[]>(
      `/api/v1/organizations/${orgId}/workspaces`,
    )
    return data
  },
  async create(orgId: string, payload: WorkspaceCreateRequest): Promise<WorkspaceResponse> {
    const { data } = await apiClient.post<WorkspaceResponse>(
      `/api/v1/organizations/${orgId}/workspaces`,
      payload,
    )
    return data
  },
  async get(workspaceId: string): Promise<WorkspaceResponse> {
    const { data } = await apiClient.get<WorkspaceResponse>(`/api/v1/workspaces/${workspaceId}`)
    return data
  },
  async updateLimits(
    workspaceId: string,
    payload: WorkspaceLimitsUpdateRequest,
  ): Promise<WorkspaceResponse> {
    const { data } = await apiClient.patch<WorkspaceResponse>(
      `/api/v1/workspaces/${workspaceId}/limits`,
      payload,
    )
    return data
  },
  async toggleKillSwitch(workspaceId: string, active: boolean): Promise<WorkspaceResponse> {
    const { data } = await apiClient.post<WorkspaceResponse>(
      `/api/v1/workspaces/${workspaceId}/kill-switch`,
      { active },
    )
    return data
  },
}

export const profileApi = {
  async get(workspaceId: string): Promise<BusinessProfileResponse | null> {
    try {
      const { data } = await apiClient.get<BusinessProfileResponse>(
        `/api/v1/workspaces/${workspaceId}/business-profile`,
      )
      return data
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 404) {
        return null
      }
      throw error
    }
  },
  async upsert(
    workspaceId: string,
    payload: BusinessProfileUpsertRequest,
  ): Promise<BusinessProfileResponse> {
    const { data } = await apiClient.put<BusinessProfileResponse>(
      `/api/v1/workspaces/${workspaceId}/business-profile`,
      payload,
    )
    return data
  },
}

export const campaignsApi = {
  async list(
    workspaceId: string,
    params?: { status?: string; limit?: number },
  ): Promise<CampaignResponse[]> {
    const { data } = await apiClient.get<CampaignResponse[]>(
      `/api/v1/workspaces/${workspaceId}/campaigns`,
      { params },
    )
    return data
  },
  async create(workspaceId: string, payload: CampaignCreateRequest): Promise<CampaignResponse> {
    const { data } = await apiClient.post<CampaignResponse>(
      `/api/v1/workspaces/${workspaceId}/campaigns`,
      payload,
    )
    return data
  },
  async get(workspaceId: string, campaignId: string): Promise<CampaignResponse> {
    const { data } = await apiClient.get<CampaignResponse>(
      `/api/v1/workspaces/${workspaceId}/campaigns/${campaignId}`,
    )
    return data
  },
  async update(
    workspaceId: string,
    campaignId: string,
    payload: CampaignUpdateRequest,
  ): Promise<CampaignResponse> {
    const { data } = await apiClient.patch<CampaignResponse>(
      `/api/v1/workspaces/${workspaceId}/campaigns/${campaignId}`,
      payload,
    )
    return data
  },
}

export const workflowsApi = {
  async start(
    workspaceId: string,
    campaignId: string,
    payload: WorkflowStartRequest,
    idempotencyKey?: string,
  ): Promise<WorkflowRunResponse> {
    const { data } = await apiClient.post<WorkflowRunResponse>(
      `/api/v1/workspaces/${workspaceId}/campaigns/${campaignId}/workflows`,
      payload,
      {
        headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
      },
    )
    return data
  },
  async list(
    workspaceId: string,
    params?: { campaign_id?: string; status?: string; limit?: number },
  ): Promise<WorkflowRunResponse[]> {
    const { data } = await apiClient.get<WorkflowRunResponse[]>(
      `/api/v1/workspaces/${workspaceId}/workflows`,
      { params },
    )
    return data
  },
  async get(workspaceId: string, workflowRunId: string): Promise<WorkflowRunResponse> {
    const { data } = await apiClient.get<WorkflowRunResponse>(
      `/api/v1/workspaces/${workspaceId}/workflows/${workflowRunId}`,
    )
    return data
  },
  async listAgentRuns(workspaceId: string, workflowRunId: string): Promise<AgentRunResponse[]> {
    const { data } = await apiClient.get<AgentRunResponse[]>(
      `/api/v1/workspaces/${workspaceId}/workflows/${workflowRunId}/agent-runs`,
    )
    return data
  },
  async listOutputs(workspaceId: string, workflowRunId: string): Promise<AgentOutputResponse[]> {
    const { data } = await apiClient.get<AgentOutputResponse[]>(
      `/api/v1/workspaces/${workspaceId}/workflows/${workflowRunId}/outputs`,
    )
    return data
  },
}

export const assetsApi = {
  async listForCampaign(
    workspaceId: string,
    campaignId: string,
    limit = 100,
  ): Promise<ContentAssetResponse[]> {
    const { data } = await apiClient.get<ContentAssetResponse[]>(
      `/api/v1/workspaces/${workspaceId}/campaigns/${campaignId}/assets`,
      { params: { limit } },
    )
    return data
  },
  async get(workspaceId: string, assetId: string): Promise<ContentAssetResponse> {
    const { data } = await apiClient.get<ContentAssetResponse>(
      `/api/v1/workspaces/${workspaceId}/assets/${assetId}`,
    )
    return data
  },
  async createVersion(
    workspaceId: string,
    assetId: string,
    payload: ContentAssetVersionRequest,
  ): Promise<ContentAssetResponse> {
    const { data } = await apiClient.post<ContentAssetResponse>(
      `/api/v1/workspaces/${workspaceId}/assets/${assetId}/versions`,
      payload,
    )
    return data
  },
}

export const approvalsApi = {
  async create(
    workspaceId: string,
    workflowRunId: string,
    payload: ApprovalCreateRequest,
    idempotencyKey?: string,
  ): Promise<ApprovalResponse> {
    const { data } = await apiClient.post<ApprovalResponse>(
      `/api/v1/workspaces/${workspaceId}/workflows/${workflowRunId}/approvals`,
      payload,
      {
        headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
      },
    )
    return data
  },
  async listPending(workspaceId: string, limit = 50): Promise<ApprovalResponse[]> {
    const { data } = await apiClient.get<ApprovalResponse[]>(
      `/api/v1/workspaces/${workspaceId}/approvals`,
      { params: { limit } },
    )
    return data
  },
  async get(workspaceId: string, approvalId: string): Promise<ApprovalResponse> {
    const { data } = await apiClient.get<ApprovalResponse>(
      `/api/v1/workspaces/${workspaceId}/approvals/${approvalId}`,
    )
    return data
  },
  async decide(
    workspaceId: string,
    approvalId: string,
    payload: ApprovalDecisionRequest,
  ): Promise<ApprovalDecisionResponse> {
    const { data } = await apiClient.post<ApprovalDecisionResponse>(
      `/api/v1/workspaces/${workspaceId}/approvals/${approvalId}/decide`,
      payload,
    )
    return data
  },
}

export const auditApi = {
  async list(
    workspaceId: string,
    params?: { action?: string; limit?: number },
  ): Promise<AuditLogResponse[]> {
    const { data } = await apiClient.get<AuditLogResponse[]>(
      `/api/v1/workspaces/${workspaceId}/audit-logs`,
      { params },
    )
    return data
  },
}
