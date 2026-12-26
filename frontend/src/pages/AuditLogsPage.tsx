import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { RefreshCw, ScrollText, Search } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { Badge, DemoModeBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { Input } from '../components/ui/FormControls'
import { hasPermission } from '../lib/constants'
import { formatDateTime, formatShortId, humanizeLabel } from '../lib/format'
import { auditApi } from '../services/api'
import type { AuditLogResponse } from '../types/api'

export function AuditLogsPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const workspaceId = activeWorkspace?.id ?? ''
  const canView = hasPermission(activeRole, 'view_audit_logs')
  const [actionFilter, setActionFilter] = useState('')

  const auditQuery = useQuery({
    queryKey: ['audit', workspaceId, actionFilter.trim() || 'all'],
    queryFn: () =>
      auditApi.list(workspaceId, {
        action: actionFilter.trim() || undefined,
        limit: 100,
      }),
    enabled: Boolean(workspaceId) && canView,
  })

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<ScrollText className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace to inspect append-only audit logs."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit Logs"
        description="Immutable append-only activity log for security, workflow, and governance events."
        badge={<DemoModeBadge compact />}
        actions={
          canView ? (
            <Button variant="secondary" size="sm" onClick={() => auditQuery.refetch()}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh
            </Button>
          ) : null
        }
      />

      {!canView ? (
        <EmptyState
          icon={<ScrollText className="h-6 w-6 text-amber-400" />}
          title="Restricted access"
          description={`Viewing audit logs requires Approver, Admin, or Owner role. Your current role is ${humanizeLabel(activeRole ?? '')}.`}
        />
      ) : (
        <>
          <div className="relative max-w-md">
            <Search
              className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500"
              aria-hidden="true"
            />
            <Input
              id="audit-action-filter"
              name="action_filter"
              aria-label="Filter by exact action name"
              placeholder="Exact action filter (e.g. campaign_created)…"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="pl-9"
            />
          </div>

          {auditQuery.isError ? (
            <ErrorAlert
              title="Failed to load audit logs"
              error={auditQuery.error}
              onRetry={() => auditQuery.refetch()}
            />
          ) : auditQuery.isLoading ? (
            <TableSkeleton rows={6} />
          ) : (
            <DataTable<AuditLogResponse>
              data={auditQuery.data ?? []}
              rowKey={(e) => e.id}
              emptyMessage="No audit log entries found."
              columns={[
                {
                  key: 'action',
                  header: 'Action',
                  render: (e) => (
                    <div>
                      <p className="font-medium text-white">{humanizeLabel(e.action)}</p>
                      <p className="font-mono text-[11px] text-slate-500">{e.action}</p>
                    </div>
                  ),
                },
                {
                  key: 'actor',
                  header: 'Actor',
                  render: (e) => (
                    <div className="space-y-0.5">
                      <Badge tone={e.actor_type === 'system' ? 'violet' : 'blue'}>
                        {humanizeLabel(e.actor_type)}
                      </Badge>
                      <p className="font-mono text-[11px] text-slate-400" title={e.actor_id}>
                        {formatShortId(e.actor_id, 12)}
                      </p>
                    </div>
                  ),
                },
                {
                  key: 'target',
                  header: 'Entity',
                  render: (e) => (
                    <div className="text-xs">
                      <p className="text-slate-200">{humanizeLabel(e.target_type)}</p>
                      <p className="font-mono text-[11px] text-slate-500" title={e.target_id ?? ''}>
                        {formatShortId(e.target_id, 12)}
                      </p>
                    </div>
                  ),
                },
                {
                  key: 'correlation',
                  header: 'Correlation',
                  render: (e) => (
                    <span className="font-mono text-[11px] text-slate-400" title={e.correlation_id}>
                      {formatShortId(e.correlation_id, 14)}
                    </span>
                  ),
                },
                {
                  key: 'created_at',
                  header: 'Timestamp',
                  render: (e) => (
                    <span className="text-xs whitespace-nowrap text-slate-400">
                      {formatDateTime(e.created_at)}
                    </span>
                  ),
                },
              ]}
            />
          )}
        </>
      )}
    </div>
  )
}
