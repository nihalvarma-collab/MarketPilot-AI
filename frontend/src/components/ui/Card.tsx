import type { ReactNode } from 'react'
import { cn } from '../../lib/format'

export function Card({
  className,
  children,
}: {
  className?: string
  children: ReactNode
}) {
  return <div className={cn('mp-card rounded-2xl p-5', className)}>{children}</div>
}

export function PageHeader({
  title,
  description,
  badge,
  actions,
}: {
  title: string
  description?: string
  badge?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
          {badge}
        </div>
        {description ? <p className="mt-1 text-sm text-slate-400">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  )
}

export function StatCard({
  label,
  value,
  hint,
  icon,
  accent = 'blue',
}: {
  label: string
  value: string | number
  hint?: string
  icon: ReactNode
  accent?: 'blue' | 'violet' | 'emerald' | 'amber' | 'rose'
}) {
  const accentBg =
    accent === 'violet'
      ? 'bg-violet-500/15 text-violet-300 border-violet-500/30'
      : accent === 'emerald'
        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
        : accent === 'amber'
          ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
          : accent === 'rose'
            ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
            : 'bg-blue-500/15 text-blue-300 border-blue-500/30'
  return (
    <Card className="mp-card-hover flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium tracking-wider text-slate-400 uppercase">{label}</span>
        <div className={cn('flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border', accentBg)}>
          {icon}
        </div>
      </div>
      <div>
        <div className="text-3xl font-semibold tracking-tight text-white">{value}</div>
        {hint ? <p className="mt-1 text-xs text-slate-400">{hint}</p> : null}
      </div>
    </Card>
  )
}
