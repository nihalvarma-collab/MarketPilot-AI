import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Megaphone, Plus, Search } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input, Select, Textarea } from '../components/ui/FormControls'
import { Modal } from '../components/ui/Modal'
import { hasPermission } from '../lib/constants'
import { formatCurrency, formatDateTime } from '../lib/format'
import { campaignsApi } from '../services/api'
import type { CampaignResponse } from '../types/api'

const createCampaignSchema = z.object({
  name: z.string().min(2, 'At least 2 characters').max(200),
  objective: z.string().min(5, 'At least 5 characters').max(2000),
  budget_cap_usd: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid USD amount'),
})

export function CampaignsPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const workspaceId = activeWorkspace?.id ?? ''
  const canCreate = hasPermission(activeRole, 'run_campaigns')

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [createOpen, setCreateOpen] = useState(false)

  const campaignsQuery = useQuery({
    queryKey: ['campaigns', workspaceId, statusFilter || 'all'],
    queryFn: () =>
      campaignsApi.list(workspaceId, {
        status: statusFilter || undefined,
        limit: 100,
      }),
    enabled: Boolean(workspaceId),
  })

  const form = useForm<z.infer<typeof createCampaignSchema>>({
    resolver: zodResolver(createCampaignSchema),
    defaultValues: { name: '', objective: '', budget_cap_usd: '500.00' },
  })

  const createMutation = useMutation({
    mutationFn: (payload: z.infer<typeof createCampaignSchema>) =>
      campaignsApi.create(workspaceId, payload),
    onSuccess: async (camp) => {
      await queryClient.invalidateQueries({ queryKey: ['campaigns', workspaceId] })
      form.reset()
      setCreateOpen(false)
      toast.success('Campaign created', `${camp.name} created in Demo Mode.`)
      navigate(`/campaigns/${camp.id}`)
    },
    onError: (err) => toast.error('Could not create campaign', (err as Error).message),
  })

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const rows = campaignsQuery.data ?? []
    if (!q) return rows
    return rows.filter(
      (c) => c.name.toLowerCase().includes(q) || c.objective.toLowerCase().includes(q),
    )
  }, [campaignsQuery.data, search])

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<Megaphone className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace from the sidebar to manage campaigns."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Campaigns"
        description="Create, filter, and inspect simulated Demo Mode campaigns."
        badge={<DemoModeBadge compact />}
        actions={
          canCreate ? (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Campaign
            </Button>
          ) : null
        }
      />

      {/* Search & Status Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500"
            aria-hidden="true"
          />
          <Input
            id="campaign-search"
            name="campaign_search"
            aria-label="Search campaigns"
            placeholder="Search by campaign name or objective…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select
          id="campaign-status-filter"
          name="campaign_status"
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="sm:w-48"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="active">Active</option>
          <option value="paused">Paused</option>
          <option value="completed">Completed</option>
          <option value="archived">Archived</option>
        </Select>
      </div>

      {campaignsQuery.isError ? (
        <ErrorAlert
          title="Failed to load campaigns"
          error={campaignsQuery.error}
          onRetry={() => campaignsQuery.refetch()}
        />
      ) : campaignsQuery.isLoading ? (
        <TableSkeleton rows={5} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Megaphone className="h-6 w-6" />}
          title="No campaigns match"
          description={
            search || statusFilter
              ? 'Adjust your search query or status filter.'
              : 'Create your first campaign to launch MarketPilot AI workflows.'
          }
          action={
            canCreate && !search && !statusFilter ? (
              <Button onClick={() => setCreateOpen(true)}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Create Campaign
              </Button>
            ) : null
          }
        />
      ) : (
        <DataTable<CampaignResponse>
          data={filtered}
          rowKey={(c) => c.id}
          onRowClick={(c) => navigate(`/campaigns/${c.id}`)}
          columns={[
            {
              key: 'name',
              header: 'Campaign',
              render: (c) => (
                <div className="min-w-0 max-w-md">
                  <p className="truncate font-medium text-white">{c.name}</p>
                  <p className="truncate text-xs text-slate-400">{c.objective}</p>
                </div>
              ),
            },
            {
              key: 'status',
              header: 'Status',
              render: (c) => <StatusBadge status={c.status} />,
            },
            {
              key: 'budget',
              header: 'Budget Cap',
              render: (c) => (
                <span className="font-mono text-xs text-slate-200">
                  {formatCurrency(c.budget_cap_usd)}
                </span>
              ),
            },
            {
              key: 'mode',
              header: 'Mode',
              render: (c) =>
                c.is_simulated ? <Badge tone="violet">Simulated</Badge> : <Badge>Standard</Badge>,
            },
            {
              key: 'created_at',
              header: 'Created',
              render: (c) => (
                <span className="text-xs whitespace-nowrap text-slate-400">
                  {formatDateTime(c.created_at)}
                </span>
              ),
            },
          ]}
        />
      )}

      <Modal
        open={createOpen}
        title="Create Campaign"
        description="Creates a simulated Demo Mode campaign inside your active workspace."
        onClose={() => setCreateOpen(false)}
      >
        <form
          onSubmit={form.handleSubmit((v) => createMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel
            htmlFor="camp-name"
            label="Campaign name"
            error={form.formState.errors.name?.message}
          >
            <Input
              id="camp-name"
              placeholder="Summer Cold Brew Launch"
              {...form.register('name')}
            />
          </FieldLabel>
          <FieldLabel
            htmlFor="camp-objective"
            label="Objective"
            error={form.formState.errors.objective?.message}
          >
            <Textarea
              id="camp-objective"
              placeholder="Drive first-time Starter Kit orders among remote workers over 4 weeks."
              {...form.register('objective')}
            />
          </FieldLabel>
          <FieldLabel
            htmlFor="camp-budget"
            label="Budget cap (USD)"
            error={form.formState.errors.budget_cap_usd?.message}
          >
            <Input id="camp-budget" {...form.register('budget_cap_usd')} />
          </FieldLabel>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={createMutation.isPending}>
              Create Campaign
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
