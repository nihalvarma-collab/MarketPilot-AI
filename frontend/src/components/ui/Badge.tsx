import type { ReactNode } from 'react'
import { ShieldCheck } from 'lucide-react'
import { cn, humanizeLabel } from '../../lib/format'

export type BadgeTone = 'neutral' | 'blue' | 'violet' | 'emerald' | 'amber' | 'rose'

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: 'border-slate-700 bg-slate-800/80 text-slate-300',
  blue: 'border-blue-500/35 bg-blue-500/15 text-blue-300',
  violet: 'border-violet-500/35 bg-violet-500/15 text-violet-300',
  emerald: 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
  amber: 'border-amber-500/35 bg-amber-500/15 text-amber-300',
  rose: 'border-rose-500/35 bg-rose-500/15 text-rose-300',
}

export function Badge({
  tone = 'neutral',
  className,
  children,
}: {
  tone?: BadgeTone
  className?: string
  children: ReactNode
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap',
        TONE_CLASSES[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase()
  let tone: BadgeTone = 'neutral'
  if (
    ['completed', 'active', 'approved', 'simulated_published', 'ok', 'ready'].includes(normalized)
  ) {
    tone = 'emerald'
  } else if (['running', 'queued', 'retrying', 'demo'].includes(normalized)) {
    tone = 'blue'
  } else if (['awaiting_approval', 'pending', 'pending_approval', 'paused'].includes(normalized)) {
    tone = 'amber'
  } else if (['failed', 'rejected', 'expired', 'cancelled', 'error'].includes(normalized)) {
    tone = 'rose'
  } else if (['planned', 'draft'].includes(normalized)) {
    tone = 'violet'
  }
  return <Badge tone={tone}>{humanizeLabel(status)}</Badge>
}

export function DemoModeBadge({ compact = false }: { compact?: boolean }) {
  return (
    <Badge tone="violet" className={compact ? 'px-2 py-0.5 text-[11px]' : undefined}>
      <ShieldCheck className="h-3 w-3" aria-hidden="true" />
      {compact ? 'Demo Mode' : 'Demo Mode · Simulated Only'}
    </Badge>
  )
}
