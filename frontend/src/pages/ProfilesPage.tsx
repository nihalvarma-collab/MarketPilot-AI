import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Briefcase, Save } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { DemoModeBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, PageHeader } from '../components/ui/Card'
import { CardSkeleton, EmptyState, ErrorAlert } from '../components/ui/Feedback'
import { FieldLabel, Input, Textarea } from '../components/ui/FormControls'
import { hasPermission } from '../lib/constants'
import { formatDateTime, splitCommaList } from '../lib/format'
import { profileApi } from '../services/api'

const profileSchema = z.object({
  brand_name: z.string().min(2, 'At least 2 characters').max(200),
  industry: z.string().min(2, 'At least 2 characters').max(200),
  tagline: z.string().max(200),
  brand_voice: z.string(),
  products_services: z.string(),
  target_markets: z.string(),
  prohibited_claims: z.string(),
})

type ProfileFormValues = z.infer<typeof profileSchema>

export function ProfilesPage() {
  const { activeWorkspace, activeRole } = useAuth()
  const toast = useToast()
  const queryClient = useQueryClient()
  const workspaceId = activeWorkspace?.id ?? ''
  const canEdit = hasPermission(activeRole, 'edit_profile')

  const profileQuery = useQuery({
    queryKey: ['business-profile', workspaceId],
    queryFn: () => profileApi.get(workspaceId),
    enabled: Boolean(workspaceId),
  })

  const form = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      brand_name: '',
      industry: '',
      tagline: '',
      brand_voice: '',
      products_services: '',
      target_markets: '',
      prohibited_claims: '',
    },
  })

  useEffect(() => {
    const p = profileQuery.data
    if (p) {
      form.reset({
        brand_name: p.brand_name,
        industry: p.industry,
        tagline: p.tagline,
        brand_voice: p.brand_voice.join(', '),
        products_services: p.products_services.join(', '),
        target_markets: p.target_markets.join(', '),
        prohibited_claims: p.prohibited_claims.join(', '),
      })
    }
  }, [profileQuery.data, form])

  const upsertMutation = useMutation({
    mutationFn: (values: ProfileFormValues) =>
      profileApi.upsert(workspaceId, {
        brand_name: values.brand_name,
        industry: values.industry,
        tagline: values.tagline,
        brand_voice: splitCommaList(values.brand_voice),
        products_services: splitCommaList(values.products_services),
        target_markets: splitCommaList(values.target_markets),
        prohibited_claims: splitCommaList(values.prohibited_claims),
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['business-profile', workspaceId] })
      toast.success('Business profile saved', 'Updated brand context for AI workflows.')
    },
    onError: (err) => toast.error('Could not save profile', (err as Error).message),
  })

  if (!activeWorkspace) {
    return (
      <EmptyState
        icon={<Briefcase className="h-6 w-6" />}
        title="No workspace selected"
        description="Select a workspace to manage its business profile."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Business Profile"
        description="Defines brand voice, offerings, target markets, and prohibited claims used by MarketPilot AI agents."
        badge={<DemoModeBadge compact />}
      />

      {profileQuery.isError ? (
        <ErrorAlert
          title="Failed to load business profile"
          error={profileQuery.error}
          onRetry={() => profileQuery.refetch()}
        />
      ) : profileQuery.isLoading ? (
        <CardSkeleton lines={6} />
      ) : (
        <Card>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
            <div>
              <h2 className="text-base font-semibold text-white">
                {profileQuery.data ? profileQuery.data.brand_name : 'Create Workspace Business Profile'}
              </h2>
              <p className="text-xs text-slate-400">
                {profileQuery.data
                  ? `Last updated ${formatDateTime(profileQuery.data.updated_at)} · Simulated: ${profileQuery.data.is_simulated ? 'Yes' : 'No'}`
                  : 'No profile saved yet for this workspace. Fill out the fields below to create one.'}
              </p>
            </div>
            {!canEdit ? (
              <span className="text-xs text-amber-300">
                Read-only (requires Marketer, Admin, or Owner role)
              </span>
            ) : null}
          </div>

          <form
            onSubmit={form.handleSubmit((v) => upsertMutation.mutate(v))}
            className="grid gap-4 md:grid-cols-2"
          >
            <FieldLabel
              htmlFor="bp-brand"
              label="Brand name"
              error={form.formState.errors.brand_name?.message}
            >
              <Input
                id="bp-brand"
                disabled={!canEdit}
                placeholder="BrewNest Coffee"
                {...form.register('brand_name')}
              />
            </FieldLabel>

            <FieldLabel
              htmlFor="bp-industry"
              label="Industry"
              error={form.formState.errors.industry?.message}
            >
              <Input
                id="bp-industry"
                disabled={!canEdit}
                placeholder="Specialty Coffee & DTC Subscriptions"
                {...form.register('industry')}
              />
            </FieldLabel>

            <div className="md:col-span-2">
              <FieldLabel
                htmlFor="bp-tagline"
                label="Tagline"
                error={form.formState.errors.tagline?.message}
              >
                <Input
                  id="bp-tagline"
                  disabled={!canEdit}
                  placeholder="Cafe-grade cold brew, zero morning rush."
                  {...form.register('tagline')}
                />
              </FieldLabel>
            </div>

            <FieldLabel
              htmlFor="bp-voice"
              label="Brand voice"
              hint="Comma-separated"
            >
              <Input
                id="bp-voice"
                disabled={!canEdit}
                placeholder="warm, straightforward, craft-focused"
                {...form.register('brand_voice')}
              />
            </FieldLabel>

            <FieldLabel
              htmlFor="bp-markets"
              label="Target markets"
              hint="Comma-separated"
            >
              <Input
                id="bp-markets"
                disabled={!canEdit}
                placeholder="Urban remote workers, Busy professionals"
                {...form.register('target_markets')}
              />
            </FieldLabel>

            <div className="md:col-span-2">
              <FieldLabel
                htmlFor="bp-products"
                label="Products & services"
                hint="Comma-separated"
              >
                <Textarea
                  id="bp-products"
                  disabled={!canEdit}
                  placeholder="Cold Brew Starter Kit, Monthly Subscription"
                  {...form.register('products_services')}
                />
              </FieldLabel>
            </div>

            <div className="md:col-span-2">
              <FieldLabel
                htmlFor="bp-prohibited"
                label="Prohibited claims"
                hint="Comma-separated brand safety guardrails"
              >
                <Textarea
                  id="bp-prohibited"
                  disabled={!canEdit}
                  placeholder="cures fatigue, guaranteed weight loss"
                  {...form.register('prohibited_claims')}
                />
              </FieldLabel>
            </div>

            {canEdit ? (
              <div className="flex justify-end md:col-span-2">
                <Button type="submit" isLoading={upsertMutation.isPending}>
                  <Save className="h-4 w-4" aria-hidden="true" />
                  Save Business Profile
                </Button>
              </div>
            ) : null}
          </form>
        </Card>
      )}
    </div>
  )
}
