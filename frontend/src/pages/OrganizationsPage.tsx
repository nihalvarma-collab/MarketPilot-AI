import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Building2, Plus, UserPlus, Users } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState, ErrorAlert, TableSkeleton } from '../components/ui/Feedback'
import { FieldLabel, Input, Select } from '../components/ui/FormControls'
import { Modal } from '../components/ui/Modal'
import { hasPermission, ROLE_ORDER } from '../lib/constants'
import { formatDateTime, formatShortId, humanizeLabel, slugify } from '../lib/format'
import { organizationsApi } from '../services/api'
import type { MembershipResponse, Role } from '../types/api'

const createOrgSchema = z.object({
  name: z.string().min(2, 'At least 2 characters').max(200),
  slug: z
    .string()
    .min(2, 'At least 2 characters')
    .max(120)
    .regex(/^[a-zA-Z0-9-]+$/, 'Only letters, numbers, and hyphens allowed'),
  workspace_name: z.string().min(2, 'At least 2 characters').max(200),
})

const addMemberSchema = z.object({
  email: z.string().email('Valid email required'),
  role: z.enum(['viewer', 'marketer', 'approver', 'admin', 'owner']),
})

export function OrganizationsPage() {
  const { activeOrg, activeRole, refreshMe, selectOrg } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const [memberOpen, setMemberOpen] = useState(false)
  const canManageOrg = hasPermission(activeRole, 'manage_org')

  const orgsQuery = useQuery({
    queryKey: ['organizations'],
    queryFn: organizationsApi.list,
  })

  const membersQuery = useQuery({
    queryKey: ['organizations', activeOrg?.organization_id, 'members'],
    queryFn: () => organizationsApi.listMembers(activeOrg!.organization_id),
    enabled: Boolean(activeOrg?.organization_id),
  })

  const orgForm = useForm<z.infer<typeof createOrgSchema>>({
    resolver: zodResolver(createOrgSchema),
    defaultValues: { name: '', slug: '', workspace_name: 'Demo Workspace' },
  })

  const memberForm = useForm<z.infer<typeof addMemberSchema>>({
    resolver: zodResolver(addMemberSchema),
    defaultValues: { email: '', role: 'viewer' },
  })

  const createOrgMutation = useMutation({
    mutationFn: organizationsApi.create,
    onSuccess: async (org) => {
      await queryClient.invalidateQueries({ queryKey: ['organizations'] })
      await refreshMe()
      selectOrg(org.id)
      orgForm.reset()
      setCreateOpen(false)
      toast.success('Organization created', `${org.name} is ready in Demo Mode.`)
    },
    onError: (err) => toast.error('Could not create organization', (err as Error).message),
  })

  const addMemberMutation = useMutation({
    mutationFn: (payload: z.infer<typeof addMemberSchema>) =>
      organizationsApi.addMember(activeOrg!.organization_id, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['organizations', activeOrg?.organization_id, 'members'],
      })
      memberForm.reset()
      setMemberOpen(false)
      toast.success('Member added', 'Organization membership created.')
    },
    onError: (err) => toast.error('Could not add member', (err as Error).message),
  })

  const roleMutation = useMutation({
    mutationFn: ({ membershipId, role }: { membershipId: string; role: Role }) =>
      organizationsApi.updateMemberRole(activeOrg!.organization_id, membershipId, { role }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['organizations', activeOrg?.organization_id, 'members'],
      })
      toast.success('Role updated')
    },
    onError: (err) => toast.error('Could not update role', (err as Error).message),
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Organizations"
        description="Manage your tenant organizations and RBAC memberships."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Organization
          </Button>
        }
      />

      {orgsQuery.isError ? (
        <ErrorAlert
          title="Failed to load organizations"
          error={orgsQuery.error}
          onRetry={() => orgsQuery.refetch()}
        />
      ) : null}

      {orgsQuery.isLoading ? (
        <TableSkeleton rows={3} />
      ) : (orgsQuery.data ?? []).length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-6 w-6" />}
          title="No organizations yet"
          description="Create an organization to provision a Demo Mode workspace."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(orgsQuery.data ?? []).map((org) => {
            const isSelected = org.id === activeOrg?.organization_id
            return (
              <Card
                key={org.id}
                className={isSelected ? 'border-indigo-500/50 bg-slate-900/95' : undefined}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold text-white">{org.name}</h2>
                      {isSelected ? <Badge tone="blue">Active</Badge> : null}
                    </div>
                    <p className="mt-0.5 font-mono text-xs text-slate-400">/{org.slug}</p>
                  </div>
                  <Badge tone="violet">{humanizeLabel(org.plan_tier)}</Badge>
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                  <span>
                    Global pause: {org.global_paused ? 'Paused' : 'Active'} · Created{' '}
                    {formatDateTime(org.created_at)}
                  </span>
                  {!isSelected ? (
                    <Button variant="secondary" size="sm" onClick={() => selectOrg(org.id)}>
                      Switch
                    </Button>
                  ) : null}
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {/* Active Org Memberships */}
      {activeOrg ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                <Users className="h-5 w-5 text-indigo-400" aria-hidden="true" />
                Members — {activeOrg.name}
              </h2>
              <p className="text-xs text-slate-400">
                Note: The backend membership endpoint returns user IDs, roles, and timestamps.
              </p>
            </div>
            {canManageOrg ? (
              <Button variant="secondary" onClick={() => setMemberOpen(true)}>
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                Add Member
              </Button>
            ) : null}
          </div>

          {membersQuery.isError ? (
            <ErrorAlert
              title="Failed to load members"
              error={membersQuery.error}
              onRetry={() => membersQuery.refetch()}
            />
          ) : membersQuery.isLoading ? (
            <TableSkeleton rows={3} />
          ) : (
            <DataTable<MembershipResponse>
              data={membersQuery.data ?? []}
              rowKey={(m) => m.id}
              emptyMessage="No members found."
              columns={[
                {
                  key: 'user_id',
                  header: 'User ID',
                  render: (m) => (
                    <span className="font-mono text-xs text-slate-300" title={m.user_id}>
                      {formatShortId(m.user_id, 14)}
                    </span>
                  ),
                },
                {
                  key: 'role',
                  header: 'Role',
                  render: (m) =>
                    canManageOrg ? (
                      <select
                        id={`member-role-${m.id}`}
                        name={`member_role_${m.id}`}
                        aria-label={`Role for user ${m.user_id}`}
                        value={m.role}
                        onChange={(e) =>
                          roleMutation.mutate({
                            membershipId: m.id,
                            role: e.target.value as Role,
                          })
                        }
                        className="h-8 rounded-lg border border-slate-700 bg-slate-900 px-2 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
                      >
                        {ROLE_ORDER.map((r) => (
                          <option key={r} value={r}>
                            {humanizeLabel(r)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <Badge tone="blue">{humanizeLabel(m.role)}</Badge>
                    ),
                },
                {
                  key: 'created_at',
                  header: 'Joined',
                  render: (m) => (
                    <span className="text-xs text-slate-400">{formatDateTime(m.created_at)}</span>
                  ),
                },
              ]}
            />
          )}
        </div>
      ) : null}

      <Modal
        open={createOpen}
        title="Create Organization"
        description="Creates a new tenant organization with a starter Demo Mode workspace."
        onClose={() => setCreateOpen(false)}
      >
        <form
          onSubmit={orgForm.handleSubmit((v) => createOrgMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel
            htmlFor="org-name"
            label="Organization name"
            error={orgForm.formState.errors.name?.message}
          >
            <Input
              id="org-name"
              placeholder="Acme Coffee Co."
              {...orgForm.register('name', {
                onChange: (e) => {
                  const val = e.target.value as string
                  if (!orgForm.formState.dirtyFields.slug) {
                    orgForm.setValue('slug', slugify(val))
                  }
                },
              })}
            />
          </FieldLabel>
          <FieldLabel
            htmlFor="org-slug"
            label="Slug"
            error={orgForm.formState.errors.slug?.message}
          >
            <Input id="org-slug" placeholder="acme-coffee-co" {...orgForm.register('slug')} />
          </FieldLabel>
          <FieldLabel
            htmlFor="org-ws-name"
            label="Initial workspace name"
            error={orgForm.formState.errors.workspace_name?.message}
          >
            <Input id="org-ws-name" {...orgForm.register('workspace_name')} />
          </FieldLabel>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={createOrgMutation.isPending}>
              Create Organization
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={memberOpen}
        title="Add Organization Member"
        description="Assign an existing registered user email to this organization."
        onClose={() => setMemberOpen(false)}
      >
        <form
          onSubmit={memberForm.handleSubmit((v) => addMemberMutation.mutate(v))}
          className="space-y-4"
        >
          <FieldLabel
            htmlFor="member-email"
            label="User email"
            error={memberForm.formState.errors.email?.message}
          >
            <Input
              id="member-email"
              type="email"
              placeholder="colleague@company.com"
              {...memberForm.register('email')}
            />
          </FieldLabel>
          <FieldLabel
            htmlFor="member-role"
            label="Role"
            error={memberForm.formState.errors.role?.message}
          >
            <Select id="member-role" {...memberForm.register('role')}>
              {ROLE_ORDER.map((r) => (
                <option key={r} value={r}>
                  {humanizeLabel(r)}
                </option>
              ))}
            </Select>
          </FieldLabel>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setMemberOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={addMemberMutation.isPending}>
              Add Member
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
