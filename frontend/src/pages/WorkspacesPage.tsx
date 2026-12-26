import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Layers, Plus, ShieldAlert, Sliders } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input } from '../components/ui/FormControls'
import { ConfirmDialog, Modal } from '../components/ui/Modal'
import { hasPermission } from '../lib/constants'
import { formatCurrency, formatDateTime } from '../lib/format'
import { workspacesApi } from '../services/api'
import type { WorkspaceResponse } from '../types/api'

const createWsSchema = z.object({
  name: z.string().min(2, 'At least 2 characters').max(200),
  monthly_budget_cap_usd: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid USD amount'),
  max_agent_steps_per_run: z.coerce.number().int().min(1).max(50),
})

const limitsSchema = z.object({
  monthly_budget_cap_usd: z.string().regex(/^\d+(\.\d{1,2})?$/, 'Enter a valid USD amount'),
  max_agent_steps_per_run: z.coerce.number().int().min(1).max(50),
})

export function WorkspacesPage() {
  const { activeOrg, activeWorkspace, activeRole, selectWorkspace, refreshMe } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const [editingLimits, setEditingLimits] = useState<WorkspaceResponse | null>(null)
  const [killTarget, setKillTarget] = useState<WorkspaceResponse | null>(null)

  const canManageLimits = hasPermission(activeRole, 'manage_limits')
  const canToggleKill = hasPermission(activeRole, 'toggle_kill_switch')

  const wsQuery = useQuery({
    queryKey: ['workspaces', activeOrg?.organization_id],
    queryFn: () => workspacesApi.listForOrg(activeOrg!.organization_id),
    enabled: Boolean(activeOrg?.organization_id),
  })

  const createForm = useForm<z.infer<typeof createWsSchema>>({
    resolver: zodResolver(createWsSchema),
    defaultValues: {
      name: '',
      monthly_budget_cap_usd: '5000.00',
      max_agent_steps_per_run: 15,
    },
  })

  const limitsForm = useForm<z.infer<typeof limitsSchema>>({
    resolver: zodResolver(limitsSchema),
    defaultValues: {
      monthly_budget_cap_usd: '5000.00',
      max_agent_steps_per_run: 15,
    },
  })

  const createMutation = useMutation({
    mutationFn: (v: z.infer<typeof createWsSchema>) =>
      workspacesApi.create(activeOrg!.organization_id, v),
    onSuccess: async (ws) => {
      await queryClient.invalidateQueries({ queryKey: ['workspaces', activeOrg?.organization_id] })
      await refreshMe()
      selectWorkspace(ws.id)
      createForm.reset()
      setCreateOpen(false)
      toast.success('Workspace created', `${ws.name} initialized in Demo Mode.`)
    },
    onError: (err) => toast.error('Could not create workspace', (err as Error).message),
  })

  const limitsMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: z.infer<typeof limitsSchema> }) =>
      workspacesApi.updateLimits(id, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['workspaces', activeOrg?.organization_id] })
      setEditingLimits(null)
      toast.success('Limits updated')
    },
    onError: (err) => toast.error('Could not update limits', (err as Error).message),
  })

  const killMutation = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      workspacesApi.toggleKillSwitch(id, active),
    onSuccess: async (ws) => {
      await queryClient.invalidateQueries({ queryKey: ['workspaces', activeOrg?.organization_id] })
      await refreshMe()
      setKillTarget(null)
      toast.warning(
        ws.kill_switch_active ? 'Kill switch enabled' : 'Kill switch disabled',
        ws.kill_switch_active
          ? 'New AI workflow launches and approval requests are blocked.'
          : 'Workspace workflows may resume.',
      )
    },
    onError: (err) => toast.error('Failed to update kill switch', (err as Error).message),
  })

  if (!activeOrg) {
    return (
      <EmptyState
        icon={<Layers className="h-6 w-6" />}
        title="No organization selected"
        description="Select an organization from the sidebar to manage workspaces."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workspaces"
        description={`Demo Mode workspaces inside ${activeOrg.name}. Real Business Mode is locked on the backend.`}
        badge={<DemoModeBadge compact />}
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Demo Workspace
          </Button>
        }
      />

      {wsQuery.isError ? (
        <ErrorAlert
          title="Failed to load workspaces"
          error={wsQuery.error}
          onRetry={() => wsQuery.refetch()}
        />
      ) : null}

      {wsQuery.isLoading ? (
        <TableSkeleton rows={3} />
      ) : (wsQuery.data ?? []).length === 0 ? (
        <EmptyState
          icon={<Layers className="h-6 w-6" />}
          title="No workspaces found"
          description="Create your first Demo Mode workspace."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(wsQuery.data ?? []).map((ws) => {
            const isActive = ws.id === activeWorkspace?.id
            return (
              <Card
                key={ws.id}
                className={isActive ? 'border-indigo-500/50 bg-slate-900/95' : undefined}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold text-white">{ws.name}</h2>
                      {isActive ? <Badge tone="blue">Active</Badge> : null}
                      {ws.kill_switch_active ? <Badge tone="rose">Kill Switch On</Badge> : null}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-400">
                      Mode: {ws.workspace_mode.toUpperCase()} · Created {formatDateTime(ws.created_at)}
                    </p>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                  <div>
                    <span className="text-slate-500">Monthly Budget Cap</span>
                    <p className="mt-0.5 font-medium text-slate-100">
                      {formatCurrency(ws.monthly_budget_cap_usd)}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-500">Max Agent Steps / Run</span>
                    <p className="mt-0.5 font-medium text-slate-100">
                      {ws.max_agent_steps_per_run}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2">
                  {!isActive ? (
                    <Button size="sm" onClick={() => selectWorkspace(ws.id)}>
                      Select Workspace
                    </Button>
                  ) : null}
                  {canManageLimits ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setEditingLimits(ws)
                        limitsForm.reset({
                          monthly_budget_cap_usd: ws.monthly_budget_cap_usd,
                          max_agent_steps_per_run: ws.max_agent_steps_per_run,
                        })
                      }}
                    >
                      <Sliders className="h-3.5 w-3.5" aria-hidden="true" />
                      Edit Limits
                    </Button>
                  ) : null}
                  {canToggleKill ? (
                    <Button
                      variant={ws.kill_switch_active ? 'success' : 'danger'}
                      size="sm"
                      onClick={() => setKillTarget(ws)}
                    >
                      <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                      {ws.kill_switch_active ? 'Disable Kill Switch' : 'Enable Kill Switch'}
                    </Button>
                  ) : null}
                </div>
              </Card>
            )
          })}
        </div>
      )}

      <Modal
        open={createOpen}
        title="Create Demo Workspace"
        description="Always created in simulated Demo Mode (REAL mode is disabled server-side)."
        onClose={() => setCreateOpen(false)}
      >
        <form
          onSubmit={createForm.handleSubmit((v) => createMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel
            htmlFor="ws-name"
            label="Workspace name"
            error={createForm.formState.errors.name?.message}
          >
            <Input id="ws-name" placeholder="Summer Demo Lab" {...createForm.register('name')} />
          </FieldLabel>
          <FieldLabel
            htmlFor="ws-budget"
            label="Monthly budget cap (USD)"
            error={createForm.formState.errors.monthly_budget_cap_usd?.message}
          >
            <Input id="ws-budget" {...createForm.register('monthly_budget_cap_usd')} />
          </FieldLabel>
          <FieldLabel
            htmlFor="ws-steps"
            label="Max agent steps per run (1–50)"
            error={createForm.formState.errors.max_agent_steps_per_run?.message}
          >
            <Input id="ws-steps" type="number" {...createForm.register('max_agent_steps_per_run')} />
          </FieldLabel>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={createMutation.isPending}>
              Create Workspace
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={editingLimits !== null}
        title={`Update Limits — ${editingLimits?.name ?? ''}`}
        onClose={() => setEditingLimits(null)}
      >
        <form
          onSubmit={limitsForm.handleSubmit((v) => {
            if (editingLimits) limitsMutation.mutate({ id: editingLimits.id, payload: v })
          })}
          className="space-y-4"
        >
          <FieldLabel
            htmlFor="limit-budget"
            label="Monthly budget cap (USD)"
            error={limitsForm.formState.errors.monthly_budget_cap_usd?.message}
          >
            <Input id="limit-budget" {...limitsForm.register('monthly_budget_cap_usd')} />
          </FieldLabel>
          <FieldLabel
            htmlFor="limit-steps"
            label="Max agent steps per run (1–50)"
            error={limitsForm.formState.errors.max_agent_steps_per_run?.message}
          >
            <Input id="limit-steps" type="number" {...limitsForm.register('max_agent_steps_per_run')} />
          </FieldLabel>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditingLimits(null)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={limitsMutation.isPending}>
              Save Limits
            </Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={killTarget !== null}
        title={killTarget?.kill_switch_active ? 'Disable Kill Switch?' : 'Enable Kill Switch?'}
        description={
          killTarget?.kill_switch_active
            ? `Allow AI workflow launches and approval requests again in "${killTarget.name}"?`
            : `Immediately block new AI workflows and approval requests in "${killTarget?.name ?? ''}"?`
        }
        confirmLabel={killTarget?.kill_switch_active ? 'Disable Kill Switch' : 'Enable Kill Switch'}
        confirmVariant={killTarget?.kill_switch_active ? 'success' : 'danger'}
        isLoading={killMutation.isPending}
        onCancel={() => setKillTarget(null)}
        onConfirm={() => {
          if (killTarget) {
            killMutation.mutate({ id: killTarget.id, active: !killTarget.kill_switch_active })
          }
        }}
      />
    </div>
  )
}
