import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { ArrowLeft, Edit3, FileText, Sparkles } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { CardSkeleton, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input, Select, Textarea } from '../components/ui/FormControls'
import { Modal } from '../components/ui/Modal'
import { hasPermission } from '../lib/constants'
import { formatCurrency, formatDateTime, formatShortId, humanizeLabel } from '../lib/format'
import { assetsApi, campaignsApi, workflowsApi } from '../services/api'
import type { CampaignStatus, ContentAssetResponse, WorkflowRunResponse } from '../types/api'

const updateSchema = z.object({
  name: z.string().min(2).max(200),
  objective: z.string().min(5).max(2000),
  status: z.enum(['draft', 'active', 'paused', 'completed', 'archived']),
  budget_cap_usd: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid USD amount'),
})

export function CampaignDetailPage() {
  const { campaignId = '' } = useParams()
  const { activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const workspaceId = activeWorkspace?.id ?? ''
  const canEdit = hasPermission(activeRole, 'run_campaigns')
  const [editOpen, setEditOpen] = useState(false)

  const campQuery = useQuery({
    queryKey: ['campaign', workspaceId, campaignId],
    queryFn: () => campaignsApi.get(workspaceId, campaignId),
    enabled: Boolean(workspaceId && campaignId),
  })

  const workflowsQuery = useQuery({
    queryKey: ['workflows', workspaceId, campaignId],
    queryFn: () => workflowsApi.list(workspaceId, { campaign_id: campaignId, limit: 50 }),
    enabled: Boolean(workspaceId && campaignId),
  })

  const assetsQuery = useQuery({
    queryKey: ['assets', workspaceId, campaignId],
    queryFn: () => assetsApi.listForCampaign(workspaceId, campaignId, 100),
    enabled: Boolean(workspaceId && campaignId),
  })

  const form = useForm<z.infer<typeof updateSchema>>({
    resolver: zodResolver(updateSchema),
  })

  useEffect(() => {
    if (campQuery.data) {
      form.reset({
        name: campQuery.data.name,
        objective: campQuery.data.objective,
        status: campQuery.data.status as CampaignStatus,
        budget_cap_usd: campQuery.data.budget_cap_usd,
      })
    }
  }, [campQuery.data, form])

  const updateMutation = useMutation({
    mutationFn: (payload: z.infer<typeof updateSchema>) =>
      campaignsApi.update(workspaceId, campaignId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['campaign', workspaceId, campaignId] })
      await queryClient.invalidateQueries({ queryKey: ['campaigns', workspaceId] })
      setEditOpen(false)
      toast.success('Campaign updated')
    },
    onError: (err) => toast.error('Could not update campaign', (err as Error).message),
  })

  if (campQuery.isLoading) {
    return <CardSkeleton lines={5} />
  }

  if (campQuery.isError || !campQuery.data) {
    return (
      <div className="space-y-4">
        <Link to="/campaigns" className="inline-flex items-center gap-1.5 text-sm text-indigo-400">
          <ArrowLeft className="h-4 w-4" /> Back to Campaigns
        </Link>
        <ErrorAlert title="Campaign unavailable" error={campQuery.error} />
      </div>
    )
  }

  const camp = campQuery.data

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/campaigns"
          className="mb-3 inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-indigo-300"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Campaigns
        </Link>
        <PageHeader
          title={camp.name}
          description={camp.objective}
          badge={
            <>
              <StatusBadge status={camp.status} />
              <DemoModeBadge compact />
            </>
          }
          actions={
            canEdit ? (
              <>
                <Button variant="secondary" onClick={() => setEditOpen(true)}>
                  <Edit3 className="h-4 w-4" aria-hidden="true" />
                  Edit Campaign
                </Button>
                <Link to={`/workflows?campaignId=${camp.id}`}>
                  <Button>
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                    Start AI Workflow
                  </Button>
                </Link>
              </>
            ) : null
          }
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <p className="text-xs text-slate-400 uppercase">Budget Cap</p>
          <p className="mt-1 text-xl font-semibold text-white">
            {formatCurrency(camp.budget_cap_usd)}
          </p>
        </Card>
        <Card>
          <p className="text-xs text-slate-400 uppercase">Execution Mode</p>
          <p className="mt-1 text-xl font-semibold text-white">
            {camp.is_simulated ? 'Simulated (Demo)' : 'Standard'}
          </p>
        </Card>
        <Card>
          <p className="text-xs text-slate-400 uppercase">Created</p>
          <p className="mt-1 text-base font-medium text-slate-200">
            {formatDateTime(camp.created_at)}
          </p>
        </Card>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">Workflow Runs</h2>
        {workflowsQuery.isLoading ? (
          <TableSkeleton rows={3} />
        ) : (
          <DataTable<WorkflowRunResponse>
            data={workflowsQuery.data ?? []}
            rowKey={(w) => w.id}
            emptyMessage="No workflow runs for this campaign yet."
            columns={[
              {
                key: 'id',
                header: 'Run ID',
                render: (w) => (
                  <Link
                    to={`/workflows?runId=${w.id}`}
                    className="font-mono text-xs text-indigo-300 hover:underline"
                  >
                    {formatShortId(w.id, 12)}
                  </Link>
                ),
              },
              {
                key: 'intent',
                header: 'Intent',
                render: (w) => <span className="text-xs">{humanizeLabel(w.intent_type)}</span>,
              },
              {
                key: 'status',
                header: 'Status',
                render: (w) => <StatusBadge status={w.status} />,
              },
              {
                key: 'provider',
                header: 'Provider',
                render: (w) => <Badge tone="violet">{w.llm_provider}</Badge>,
              },
              {
                key: 'created_at',
                header: 'Started',
                render: (w) => (
                  <span className="text-xs text-slate-400">{formatDateTime(w.created_at)}</span>
                ),
              },
            ]}
          />
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
            <FileText className="h-5 w-5 text-indigo-400" aria-hidden="true" />
            Content Assets
          </h2>
          <Link
            to={`/assets?campaignId=${camp.id}`}
            className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            Open in Assets →
          </Link>
        </div>
        {assetsQuery.isLoading ? (
          <TableSkeleton rows={3} />
        ) : (
          <DataTable<ContentAssetResponse>
            data={assetsQuery.data ?? []}
            rowKey={(a) => a.id}
            emptyMessage="No generated assets yet. Run an AI workflow to generate simulated drafts."
            columns={[
              {
                key: 'title',
                header: 'Title',
                render: (a) => <span className="font-medium text-white">{a.title}</span>,
              },
              {
                key: 'channel',
                header: 'Channel',
                render: (a) => <Badge tone="blue">{humanizeLabel(a.channel)}</Badge>,
              },
              {
                key: 'version',
                header: 'Version',
                render: (a) => <span className="font-mono text-xs">v{a.version}</span>,
              },
              {
                key: 'status',
                header: 'Status',
                render: (a) => <StatusBadge status={a.status} />,
              },
            ]}
          />
        )}
      </section>

      <Modal open={editOpen} title="Edit Campaign" onClose={() => setEditOpen(false)}>
        <form
          onSubmit={form.handleSubmit((v) => updateMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel htmlFor="edit-name" label="Name" error={form.formState.errors.name?.message}>
            <Input id="edit-name" {...form.register('name')} />
          </FieldLabel>
          <FieldLabel
            htmlFor="edit-obj"
            label="Objective"
            error={form.formState.errors.objective?.message}
          >
            <Textarea id="edit-obj" {...form.register('objective')} />
          </FieldLabel>
          <div className="grid gap-4 sm:grid-cols-2">
            <FieldLabel htmlFor="edit-status" label="Status">
              <Select id="edit-status" {...form.register('status')}>
                <option value="draft">Draft</option>
                <option value="active">Active</option>
                <option value="paused">Paused</option>
                <option value="completed">Completed</option>
                <option value="archived">Archived</option>
              </Select>
            </FieldLabel>
            <FieldLabel
              htmlFor="edit-budget"
              label="Budget cap (USD)"
              error={form.formState.errors.budget_cap_usd?.message}
            >
              <Input id="edit-budget" {...form.register('budget_cap_usd')} />
            </FieldLabel>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={updateMutation.isPending}>
              Save Changes
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
