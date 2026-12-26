import type { Role, WorkflowIntent } from '../types/api'

export const BREWNEST_SEED_KEY = 'brewnest-summer-cold-brew'
export const BREWNEST_SEO_SEED_KEY = 'brewnest-seo-home-brewing-90d'

export interface WorkflowIntentOption {
  value: WorkflowIntent
  label: string
  description: string
}

export const WORKFLOW_INTENT_OPTIONS: WorkflowIntentOption[] = [
  {
    value: 'full_campaign',
    label: 'Full Campaign (9 Agents)',
    description:
      'Research → Persona → Strategy → Copy → Creative → Social → Email → Brand Safety → Analytics',
  },
  {
    value: 'seo_content_strategy',
    label: 'SEO & Content Strategy (6 Agents)',
    description: 'Research → Persona → SEO Keyword → Strategy → Copy → Brand Safety',
  },
  {
    value: 'strategy_only',
    label: 'Strategy Only (2 Agents)',
    description: 'Market Research → Campaign Strategy',
  },
  {
    value: 'channel_preparation',
    label: 'Channel Preparation (6 Agents)',
    description: 'Strategy → Copy → Social → Email → Creative → Brand Safety',
  },
  {
    value: 'analytics_review',
    label: 'Analytics Review (1 Agent)',
    description: 'Simulated KPI & Channel Performance Review',
  },
]

export const ROLE_ORDER: Role[] = ['viewer', 'marketer', 'approver', 'admin', 'owner']

export type PermissionKey =
  | 'read_workspace'
  | 'edit_profile'
  | 'run_campaigns'
  | 'edit_assets'
  | 'approve_actions'
  | 'view_audit_logs'
  | 'manage_integrations'
  | 'manage_limits'
  | 'toggle_kill_switch'
  | 'manage_org'

export const ROLE_PERMISSIONS: Record<Role, ReadonlySet<PermissionKey>> = {
  viewer: new Set<PermissionKey>(['read_workspace']),
  marketer: new Set<PermissionKey>([
    'read_workspace',
    'edit_profile',
    'run_campaigns',
    'edit_assets',
  ]),
  approver: new Set<PermissionKey>(['read_workspace', 'approve_actions', 'view_audit_logs']),
  admin: new Set<PermissionKey>([
    'read_workspace',
    'edit_profile',
    'run_campaigns',
    'edit_assets',
    'approve_actions',
    'view_audit_logs',
    'manage_integrations',
    'manage_limits',
    'toggle_kill_switch',
  ]),
  owner: new Set<PermissionKey>([
    'read_workspace',
    'edit_profile',
    'run_campaigns',
    'edit_assets',
    'approve_actions',
    'view_audit_logs',
    'manage_integrations',
    'manage_limits',
    'toggle_kill_switch',
    'manage_org',
  ]),
}

export function hasPermission(role: Role | undefined | null, permission: PermissionKey): boolean {
  if (!role) return false
  return ROLE_PERMISSIONS[role]?.has(permission) ?? false
}

export interface AgentCatalogEntry {
  agentId: string
  displayName: string
  status: 'active' | 'planned'
  description: string
  allowedTools: string[]
  requiresApproval: boolean
  phaseNote: string
}

// Mirrors backend/src/marketpilot/agents/registry.py faithfully (10 active, 0 planned).
export const AGENT_CATALOG: AgentCatalogEntry[] = [
  {
    agentId: 'market_research',
    displayName: 'Market Research',
    status: 'active',
    description: 'Synthesizes simulated category trends, competitors, opportunities, and SWOT highlights.',
    allowedTools: ['read_demo_fixtures'],
    requiresApproval: false,
    phaseNote: 'Active (Mock/Demo Mode)',
  },
  {
    agentId: 'campaign_strategy',
    displayName: 'Campaign Strategy',
    status: 'active',
    description: 'Builds budget allocation plans, milestones, core messaging, and KPI targets.',
    allowedTools: ['budget_calculator'],
    requiresApproval: false,
    phaseNote: 'Active (Mock/Demo Mode)',
  },
  {
    agentId: 'content_copywriting',
    displayName: 'Content & Copywriting',
    status: 'active',
    description: 'Produces brand-checked draft landing page, social ad, and email teaser copy.',
    allowedTools: ['brand_safety_check', 'sim_record_draft'],
    requiresApproval: true,
    phaseNote: 'Active (Mock/Demo Mode)',
  },
  {
    agentId: 'audience_persona',
    displayName: 'Audience & Persona',
    status: 'active',
    description: 'Builds target segments, ICP personas, pain points, objections, and messaging angles.',
    allowedTools: [],
    requiresApproval: false,
    phaseNote: 'Phase 8A active (Mock/Demo Mode)',
  },
  {
    agentId: 'seo_keyword',
    displayName: 'SEO & Keyword',
    status: 'active',
    description: 'Generates keyword clusters, search intent maps, meta tags, and internal linking guidance.',
    allowedTools: ['read_demo_fixtures'],
    requiresApproval: false,
    phaseNote: 'Phase 8A active (Mock/Demo Mode)',
  },
  {
    agentId: 'social_media',
    displayName: 'Social Media',
    status: 'active',
    description: 'Prepares platform-specific social drafts and simulated publishing payloads (approval required).',
    allowedTools: ['sim_publish_social'],
    requiresApproval: true,
    phaseNote: 'Phase 8B active (Mock/Demo Mode — drafts only)',
  },
  {
    agentId: 'email_marketing',
    displayName: 'Email Marketing',
    status: 'active',
    description: 'Builds segmented email sequences, A/B variants, and simulated send payloads (approval required).',
    allowedTools: ['sim_send_email'],
    requiresApproval: true,
    phaseNote: 'Phase 8B active (Mock/Demo Mode — drafts only)',
  },
  {
    agentId: 'creative_direction',
    displayName: 'Creative Direction',
    status: 'active',
    description: 'Creates text-only visual concepts, color palettes, typography notes, and image prompts.',
    allowedTools: [],
    requiresApproval: true,
    phaseNote: 'Phase 8B active (Mock/Demo Mode — text briefs only)',
  },
  {
    agentId: 'analytics_optimization',
    displayName: 'Analytics & Optimization',
    status: 'active',
    description: 'Evaluates simulated KPI metrics, underperforming channels, and next-cycle experiments.',
    allowedTools: ['sim_record_analytics'],
    requiresApproval: false,
    phaseNote: 'Phase 8C active (Mock/Demo Mode — simulated metrics)',
  },
  {
    agentId: 'brand_safety',
    displayName: 'Brand Safety & Compliance',
    status: 'active',
    description: 'Reviews all generated drafts with non-overridable deterministic prohibited-claim blocking.',
    allowedTools: ['brand_safety_check'],
    requiresApproval: false,
    phaseNote: 'Phase 8C active (deterministic non-overridable checks)',
  },
]

export const SIMULATED_ACTION_PRESETS = [
  {
    action_type: 'social_post' as const,
    tool_name: 'sim_publish_social',
    agent_id: 'social_media',
    label: 'Simulated Social Post',
  },
  {
    action_type: 'email_send' as const,
    tool_name: 'sim_send_email',
    agent_id: 'email_marketing',
    label: 'Simulated Email Send',
  },
  {
    action_type: 'analytics_event' as const,
    tool_name: 'sim_record_analytics',
    agent_id: 'analytics_optimization',
    label: 'Simulated Analytics Event',
  },
]

export const STORAGE_KEYS = {
  selectedOrgId: 'mp_selected_org_id',
  selectedWorkspaceId: 'mp_selected_workspace_id',
} as const
