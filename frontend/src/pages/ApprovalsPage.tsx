import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, CheckSquare, Search, ShieldCheck, XCircle } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge, DemoModeBadge, StatusBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input, Textarea } from '../components/ui/FormControls'
import { Modal } from '../components/ui/Modal'
import { hasPermission } from '../lib/constants'
import { formatDateTime, formatShortId, humanizeLabel } from '../lib/format'
import { approvalsApi } from '../services/api'
import type { ApprovalDecisionResponse, ApprovalResponse } from '../types/api'

export function ApprovalsPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const workspaceId = activeWorkspace?.id ?? ''
  const canApprove = hasPermission(activeRole, 'approve_actions')

  const [selected, setSelected] = useState<ApprovalResponse | null>(null)
  const [notes, setNotes] = useState('')
  const [lookupId, setLookupId] = useState('')
  const [lookupResult, setLookupResult] = useState<ApprovalResponse | null>(null)
  const [lookupError, setLookupError] = useState<unknown>(null)
  const [recentDecisions, setRecentDecisions] = useState<ApprovalDecisionResponse[]>([])

  const pendingQuery = useQuery({
    queryKey: ['approvals', 'pending', workspaceId],
    queryFn: () => approvalsApi.listPending(workspaceId, 50),
    enabled: Boolean(workspaceId),
  })

  const decideMutation = useMutation({
    mutationFn: ({
      approval,
      decision,
    }: {
      approval: ApprovalResponse
      decision: 'approved' | 'rejected'
    }) =>
      // Server derives decider_role exclusively from TenantContext — never sent by browser.
      approvalsApi.decide(workspaceId, approval.id, {
        decision,
        expected_payload_sha256: approval.payload_sha256,
        notes: notes.trim(),
      }),
    onSuccess: async (res) => {
      setRecentDecisions((prev) => [res, ...prev.slice(0, 9)])
      setSelected(null)
      setNotes('')
      await queryClient.invalidateQueries({ queryKey: ['approvals', 'pending', workspaceId] })
      await queryClient.invalidateQueries({ queryKey: ['workflows', workspaceId] })
      await queryClient.invalidateQueries({ queryKey: ['assets', workspaceId] })
      toast.success(
        res.approval.status === 'approved'
          ? 'Simulated action approved'
          : 'Approval request rejected',
        `Flow status: ${humanizeLabel(res.flow_status)} · External network called: ${res.external_network_called ? 'Yes' : 'No'}.`,
      )
    },
    onError: (err) => toast.error('Decision failed', (err as Error).message),
  })

  const handleLookup = async (e: React.FormEvent) => {
    e.preventDefault()
    const id = lookupId.trim()
    if (!id) return
    setLookupError(null)
    setLookupResult(null)
    try {
      const result = await approvalsApi.get(workspaceId, id)
      setLookupResult(result)
    } catch (err) {
      setLookupError(err)
    }
  }

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<CheckSquare className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace to review pending approvals."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Approval Center"
        description="Review and decide human-in-the-loop gates for simulated actions. Decider role is enforced strictly server-side."
        badge={<DemoModeBadge compact />}
      />

      {!canApprove ? (
        <div className="rounded-2xl border border-amber-500/35 bg-amber-950/30 p-4 text-sm text-amber-200">
          Your current role (<strong>{humanizeLabel(activeRole ?? '')}</strong>) can view pending
          approvals, but approving or rejecting requires <strong>Approver</strong>,{' '}
          <strong>Admin</strong>, or <strong>Owner</strong>.
        </div>
      ) : null}

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white">Pending Approvals</h2>
          <p className="text-xs text-slate-400">
            Backend list endpoint returns pending approvals only.
          </p>
        </div>

        {pendingQuery.isError ? (
          <ErrorAlert
            title="Failed to load pending approvals"
            error={pendingQuery.error}
            onRetry={() => pendingQuery.refetch()}
          />
        ) : pendingQuery.isLoading ? (
          <TableSkeleton rows={4} />
        ) : (pendingQuery.data ?? []).length === 0 ? (
          <EmptyState
            icon={<ShieldCheck className="h-6 w-6 text-emerald-400" />}
            title="No pending approvals"
            description="Request a simulated approval from any completed run in AI Workflow Center."
          />
        ) : (
          <DataTable<ApprovalResponse>
            data={pendingQuery.data ?? []}
            rowKey={(a) => a.id}
            onRowClick={(a) => {
              setSelected(a)
              setNotes('')
            }}
            columns={[
              {
                key: 'action_type',
                header: 'Simulated Action',
                render: (a) => (
                  <div>
                    <p className="font-medium text-white">{humanizeLabel(a.action_type)}</p>
                    <p className="font-mono text-[11px] text-slate-400">
                      {formatShortId(a.id, 12)}
                    </p>
                  </div>
                ),
              },
              {
                key: 'status',
                header: 'Status',
                render: (a) => <StatusBadge status={a.status} />,
              },
              {
                key: 'hash',
                header: 'Payload SHA-256',
                render: (a) => (
                  <span className="font-mono text-[11px] text-slate-300" title={a.payload_sha256}>
                    {formatShortId(a.payload_sha256, 12)}
                  </span>
                ),
              },
              {
                key: 'expires_at',
                header: 'Expires',
                render: (a) => (
                  <span className="text-xs whitespace-nowrap text-slate-400">
                    {formatDateTime(a.expires_at)}
                  </span>
                ),
              },
              {
                key: 'action',
                header: '',
                className: 'text-right',
                render: (a) => (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelected(a)
                      setNotes('')
                    }}
                  >
                    Review
                  </Button>
                ),
              },
            ]}
          />
        )}
      </section>

      {/* Decisions completed in this session */}
      {recentDecisions.length > 0 ? (
        <Card className="space-y-3">
          <h2 className="text-sm font-semibold text-white">Decisions Submitted This Session</h2>
          <ul className="divide-y divide-slate-800/80">
            {recentDecisions.map((d) => (
              <li
                key={d.approval.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-slate-200">
                    {formatShortId(d.approval.id, 12)}
                  </span>
                  <StatusBadge status={d.approval.status} />
                  <Badge tone="violet">{humanizeLabel(d.flow_status)}</Badge>
                </div>
                <span className="text-slate-400">
                  Simulated: {d.is_simulated ? 'Yes' : 'No'} · External network:{' '}
                  {d.external_network_called ? 'Yes' : 'No'}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {/* Direct Approval Lookup by ID */}
      <Card className="space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white">Inspect Approval by ID</h2>
          <p className="text-xs text-slate-400">
            Fetch any pending, approved, rejected, or expired approval record by UUID.
          </p>
        </div>
        <form onSubmit={handleLookup} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500"
              aria-hidden="true"
            />
            <Input
              id="approval-lookup-id"
              name="approval_id"
              aria-label="Approval UUID"
              placeholder="00000000-0000-0000-0000-000000000000"
              value={lookupId}
              onChange={(e) => setLookupId(e.target.value)}
              className="pl-9 font-mono text-xs"
            />
          </div>
          <Button type="submit" variant="secondary">
            Fetch Approval
          </Button>
        </form>
        {lookupError ? <ErrorAlert title="Lookup failed" error={lookupError} /> : null}
        {lookupResult ? (
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-slate-200">{lookupResult.id}</span>
              <StatusBadge status={lookupResult.status} />
            </div>
            <p className="mt-2 text-slate-400">
              Action: {humanizeLabel(lookupResult.action_type)} · Decided:{' '}
              {formatDateTime(lookupResult.decided_at)} · Notes:{' '}
              {lookupResult.decision_notes || '—'}
            </p>
          </div>
        ) : null}
      </Card>

      {/* Review & Decide Modal */}
      <Modal
        open={selected !== null}
        title="Review Simulated Action Approval"
        description="Approving resumes the LangGraph checkpoint in Demo Mode only. Zero real external actions occur."
        onClose={() => setSelected(null)}
      >
        {selected ? (
          <div className="space-y-4">
            <dl className="grid gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs sm:grid-cols-2">
              <div>
                <dt className="text-slate-500">Approval ID</dt>
                <dd className="mt-0.5 break-all font-mono text-slate-200">{selected.id}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Workflow Run</dt>
                <dd className="mt-0.5 break-all font-mono text-slate-200">
                  {selected.workflow_run_id}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-slate-500">Payload Integrity Hash (SHA-256)</dt>
                <dd className="mt-0.5 break-all font-mono text-emerald-300">
                  {selected.payload_sha256}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Action Type</dt>
                <dd className="mt-0.5 text-slate-200">{humanizeLabel(selected.action_type)}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Expires At</dt>
                <dd className="mt-0.5 text-slate-200">{formatDateTime(selected.expires_at)}</dd>
              </div>
            </dl>

            <FieldLabel htmlFor="decision-notes" label="Reviewer notes (optional)">
              <Textarea
                id="decision-notes"
                placeholder="On-brand and safe for Demo Mode simulation."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                disabled={!canApprove}
              />
            </FieldLabel>

            {canApprove ? (
              <div className="flex flex-wrap justify-end gap-2 pt-2">
                <Button
                  variant="danger"
                  isLoading={decideMutation.isPending}
                  onClick={() => decideMutation.mutate({ approval: selected, decision: 'rejected' })}
                >
                  <XCircle className="h-4 w-4" aria-hidden="true" />
                  Reject
                </Button>
                <Button
                  variant="success"
                  isLoading={decideMutation.isPending}
                  onClick={() => decideMutation.mutate({ approval: selected, decision: 'approved' })}
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  Approve (Simulated)
                </Button>
              </div>
            ) : (
              <div className="flex justify-end">
                <Button variant="secondary" onClick={() => setSelected(null)}>
                  Close
                </Button>
              </div>
            )}
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
