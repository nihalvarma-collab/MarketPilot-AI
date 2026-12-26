export type Role = 'viewer' | 'marketer' | 'approver' | 'admin' | 'owner'
export type LLMProviderName = 'mock' | 'gemini'
export type LLMProviderState =
  | 'ready'
  | 'configured_unverified'
  | 'connected'
  | 'unconfigured'
  | 'unavailable'

export interface LLMProviderStatusItem {
  name: LLMProviderName
  label: string
  model_name: string
  configured: boolean
  is_simulated: boolean
  status: LLMProviderState
  details: string
  quota_note: string
  last_verified_at: string | null
}

export interface LLMProvidersStatusResponse {
  active_provider: LLMProviderName
  default_provider: LLMProviderName
  demo_mode: boolean
  gemini_configured: boolean
  gemini_model: string
  gemini_timeout_seconds: number
  gemini_max_retries: number
  providers: LLMProviderStatusItem[]
}

export type CampaignStatus = 'draft' | 'active' | 'paused' | 'completed' | 'archived'
export type SimulatedActionType = 'social_post' | 'email_send' | 'analytics_event'
export type WorkflowIntent =
  | 'full_campaign'
  | 'seo_content_strategy'
  | 'strategy_only'
  | 'channel_preparation'
  | 'analytics_review'

export interface AgentCatalogItemResponse {
  agent_id: string
  display_name: string
  version: string
  status: 'active' | 'planned'
  allowed_tools: string[]
  requires_approval_for_outputs: boolean
  phase_note: string
}

export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    correlation_id?: string | null
    details?: Record<string, unknown>
  }
}

export interface HealthResponse {
  status: string
  app_name: string
  demo_mode: boolean
  llm_provider: string
}

export interface ReadyResponse {
  status: string
  database: string
  checkpointer?: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export interface UserSummary {
  id: string
  email: string
  full_name: string
  is_active: boolean
}

export interface WorkspaceMembershipSummary {
  id: string
  name: string
  workspace_mode: string
  kill_switch_active: boolean
}

export interface OrganizationMembershipSummary {
  organization_id: string
  name: string
  slug: string
  role: Role
  workspaces: WorkspaceMembershipSummary[]
}

export interface AuthResponse {
  user: UserSummary
  token: TokenResponse
  organization_id?: string | null
  workspace_id?: string | null
}

export interface MeResponse {
  user: UserSummary
  memberships: OrganizationMembershipSummary[]
}

export interface RegisterRequest {
  email: string
  password: string
  full_name: string
  organization_name: string
  workspace_name?: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface OrganizationResponse {
  id: string
  name: string
  slug: string
  plan_tier: string
  global_paused: boolean
  created_at: string | null
}

export interface OrganizationCreateRequest {
  name: string
  slug: string
  workspace_name?: string
}

export interface OrganizationUpdateRequest {
  name?: string
  global_paused?: boolean
}

export interface MembershipResponse {
  id: string
  organization_id: string
  user_id: string
  role: Role
  created_at: string | null
}

export interface MemberAddRequest {
  email: string
  role: Role
}

export interface MemberRoleUpdateRequest {
  role: Role
}

export interface WorkspaceResponse {
  id: string
  organization_id: string
  name: string
  workspace_mode: string
  monthly_budget_cap_usd: string
  max_agent_steps_per_run: number
  kill_switch_active: boolean
  created_at: string | null
}

export interface WorkspaceCreateRequest {
  name: string
  monthly_budget_cap_usd?: string
  max_agent_steps_per_run?: number
}

export interface WorkspaceLimitsUpdateRequest {
  monthly_budget_cap_usd?: string
  max_agent_steps_per_run?: number
}

export interface BusinessProfileResponse {
  id: string
  organization_id: string
  workspace_id: string
  brand_name: string
  industry: string
  tagline: string
  brand_voice: string[]
  products_services: string[]
  target_markets: string[]
  prohibited_claims: string[]
  is_simulated: boolean
  workspace_mode: string
  updated_at: string | null
}

export interface BusinessProfileUpsertRequest {
  brand_name: string
  industry: string
  tagline: string
  brand_voice: string[]
  products_services: string[]
  target_markets: string[]
  prohibited_claims: string[]
}

export interface CampaignResponse {
  id: string
  organization_id: string
  workspace_id: string
  name: string
  objective: string
  status: CampaignStatus
  is_simulated: boolean
  budget_cap_usd: string
  created_by: string | null
  created_at: string | null
}

export interface CampaignCreateRequest {
  name: string
  objective: string
  budget_cap_usd: string
}

export interface CampaignUpdateRequest {
  name?: string
  objective?: string
  status?: CampaignStatus
  budget_cap_usd?: string
}

export interface WorkflowStartRequest {
  campaign_goal: string
  budget_usd: string
  duration_weeks: number
  target_channels: string[]
  target_audience_hint: string
  include_copywriting: boolean
  workflow_intent?: WorkflowIntent | null
  seed_key?: string | null
}

export interface WorkflowRunResponse {
  id: string
  organization_id: string
  workspace_id: string
  campaign_id: string
  intent_type: string
  status: string
  is_simulated: boolean
  llm_provider: string
  total_cost_usd: string
  correlation_id: string
  idempotency_key: string | null
  checkpoint_thread_id: string | null
  task_plan_json: Record<string, unknown>
  error_code: string | null
  error_message: string | null
  created_at: string | null
}

export interface AgentRunResponse {
  id: string
  workflow_run_id: string
  agent_id: string
  agent_version: string
  status: string
  attempt_number: number
  input_tokens: number
  output_tokens: number
  latency_ms: number
  error_code: string | null
  error_message: string | null
  created_at: string | null
}

export interface AgentOutputResponse {
  id: string
  agent_run_id: string
  schema_version: string
  payload_json: Record<string, unknown>
  input_artifact_ids: string[]
  risk_flags: string[]
  is_simulated: boolean
  is_valid: boolean
  created_at: string | null
}

export interface ContentAssetResponse {
  id: string
  organization_id: string
  workspace_id: string
  campaign_id: string
  source_output_id: string | null
  parent_asset_id: string | null
  asset_type: string
  channel: string
  version: number
  status: string
  title: string
  body_json: Record<string, unknown>
  content_hash: string
  is_simulated: boolean
  created_at: string | null
}

export interface ContentAssetVersionRequest {
  title: string
  body_json: Record<string, unknown>
}

export interface ApprovalCreateRequest {
  action_type: SimulatedActionType
  tool_name: string
  agent_id: string
  payload: Record<string, unknown>
  content_asset_id?: string | null
  expires_in_hours?: number
}

export interface ApprovalDecisionRequest {
  decision: 'approved' | 'rejected'
  expected_payload_sha256: string
  notes?: string
}

export interface ApprovalResponse {
  id: string
  organization_id: string
  workspace_id: string
  workflow_run_id: string
  content_asset_id: string | null
  checkpoint_thread_id: string | null
  idempotency_key: string | null
  action_type: SimulatedActionType | string
  status: string
  payload_sha256: string
  requested_by_user_id: string | null
  decided_by_user_id: string | null
  decision_notes: string | null
  is_simulated: boolean
  expires_at: string
  decided_at: string | null
  created_at: string | null
}

export interface ApprovalDecisionResponse {
  approval: ApprovalResponse
  flow_status: string
  is_simulated: boolean
  external_network_called: boolean
}

export interface AuditLogResponse {
  id: string
  organization_id: string
  workspace_id: string
  actor_type: string
  actor_id: string
  action: string
  target_type: string
  target_id: string | null
  correlation_id: string
  is_simulated: boolean
  metadata_json: Record<string, unknown>
  created_at: string | null
}
