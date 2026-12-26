import { Suspense, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  Bot,
  Briefcase,
  Building2,
  CheckSquare,
  FileText,
  Layers,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  ScrollText,
  Settings,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { DemoModeBadge } from '../components/ui/Badge'
import { CardSkeleton } from '../components/ui/Feedback'
import { cn, humanizeLabel } from '../lib/format'
import { infraApi } from '../services/api'

interface NavItem {
  to: string
  label: string
  icon: typeof LayoutDashboard
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: 'Overview',
    items: [{ to: '/', label: 'Dashboard', icon: LayoutDashboard }],
  },
  {
    title: 'Workspace',
    items: [
      { to: '/campaigns', label: 'Campaigns', icon: Megaphone },
      { to: '/workflows', label: 'AI Workflows', icon: Sparkles },
      { to: '/agents', label: 'Agent Monitoring', icon: Bot },
      { to: '/approvals', label: 'Approval Center', icon: CheckSquare },
      { to: '/assets', label: 'Content Assets', icon: FileText },
    ],
  },
  {
    title: 'Management',
    items: [
      { to: '/profiles', label: 'Business Profile', icon: Briefcase },
      { to: '/workspaces', label: 'Workspaces', icon: Layers },
      { to: '/organizations', label: 'Organizations', icon: Building2 },
      { to: '/audit', label: 'Audit Logs', icon: ScrollText },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
]

export function AppLayout() {
  const {
    user,
    memberships,
    activeOrg,
    activeWorkspace,
    activeRole,
    selectOrg,
    selectWorkspace,
    logout,
  } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)

  const healthQuery = useQuery({
    queryKey: ['infra', 'health'],
    queryFn: infraApi.health,
    staleTime: 60_000,
    retry: 1,
  })

  const handleLogout = async () => {
    await logout()
    toast.info('Signed out', 'Your session has been revoked.')
    navigate('/login', { replace: true })
  }

  const renderSidebarContent = (showCloseButton: boolean, idPrefix: 'desktop' | 'mobile') => (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-violet-600 text-white shadow-lg shadow-indigo-950/60">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">MarketPilot AI</p>
            <p className="text-[10px] font-medium tracking-wider text-slate-400 uppercase">
              Marketing Ops
            </p>
          </div>
        </div>
        {showCloseButton ? (
          <button
            type="button"
            className="flex h-11 w-11 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-white"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        ) : null}
      </div>

      {/* Active Workspace Switcher */}
      <div className="border-b border-slate-800/80 p-4">
        <label
          htmlFor={`${idPrefix}-org-select`}
          className="mb-1 block text-[10px] font-semibold tracking-wider text-slate-500 uppercase"
        >
          Organization
        </label>
        <select
          id={`${idPrefix}-org-select`}
          name="organization_id"
          value={activeOrg?.organization_id ?? ''}
          onChange={(e) => selectOrg(e.target.value)}
          className="mb-3 h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
        >
          {memberships.map((m) => (
            <option key={m.organization_id} value={m.organization_id}>
              {m.name}
            </option>
          ))}
        </select>

        <label
          htmlFor={`${idPrefix}-ws-select`}
          className="mb-1 block text-[10px] font-semibold tracking-wider text-slate-500 uppercase"
        >
          Active Workspace
        </label>
        <select
          id={`${idPrefix}-ws-select`}
          name="workspace_id"
          value={activeWorkspace?.id ?? ''}
          onChange={(e) => selectWorkspace(e.target.value)}
          className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
        >
          {(activeOrg?.workspaces ?? []).map((ws) => (
            <option key={ws.id} value={ws.id}>
              {ws.name} ({humanizeLabel(ws.workspace_mode)})
            </option>
          ))}
        </select>

        {activeWorkspace?.kill_switch_active ? (
          <div className="mt-2.5 flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-950/50 px-2.5 py-1.5 text-[11px] font-medium text-rose-200">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-rose-400" aria-hidden="true" />
            Kill Switch Active
          </div>
        ) : null}
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4" aria-label="Primary navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            <p className="mb-1.5 px-3 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
              {group.title}
            </p>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
                        isActive
                          ? 'bg-gradient-to-r from-blue-600/25 to-violet-600/20 text-white ring-1 ring-indigo-500/35'
                          : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100',
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{item.label}</span>
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Sidebar Footer */}
      <div className="border-t border-slate-800/80 p-4">
        <div className="mb-3 flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-[11px] text-slate-400">
          <Activity
            className={cn(
              'h-3.5 w-3.5 shrink-0',
              healthQuery.isSuccess ? 'text-emerald-400' : healthQuery.isError ? 'text-rose-400' : 'text-amber-400',
            )}
            aria-hidden="true"
          />
          <span className="truncate">
            API:{' '}
            {healthQuery.isSuccess
              ? `Online (${healthQuery.data.llm_provider})`
              : healthQuery.isError
                ? 'Offline'
                : 'Checking…'}
          </span>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-slate-800 bg-slate-900/80 px-3 py-2 text-xs font-medium text-slate-300 transition-colors hover:border-rose-500/40 hover:bg-rose-950/30 hover:text-rose-200"
        >
          <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
          Sign Out
        </button>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800/80 bg-slate-950/85 backdrop-blur-md lg:block">
        <div className="sticky top-0 h-screen">{renderSidebarContent(false, 'desktop')}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-slate-950/75 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 h-full w-64 border-r border-slate-800 bg-slate-950">
            {renderSidebarContent(true, 'mobile')}
          </aside>
        </div>
      ) : null}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-800/80 bg-slate-950/80 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-white">
                {activeWorkspace?.name ?? 'No Workspace Selected'}
              </p>
              <p className="truncate text-xs text-slate-400">
                {activeOrg?.name ?? '—'} · Role: {activeRole ? humanizeLabel(activeRole) : '—'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden sm:inline-flex">
              <DemoModeBadge />
            </span>
            <span className="inline-flex sm:hidden">
              <DemoModeBadge compact />
            </span>
            <div className="hidden items-center gap-2 rounded-full border border-slate-800 bg-slate-900/90 py-1 pr-3 pl-1.5 md:flex">
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-blue-500 to-violet-600 text-xs font-semibold text-white">
                {user?.full_name?.slice(0, 1).toUpperCase() ?? 'U'}
              </div>
              <div className="max-w-[140px]">
                <p className="truncate text-xs font-medium text-slate-100">{user?.full_name}</p>
                <p className="truncate text-[10px] text-slate-400">{user?.email}</p>
              </div>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Suspense fallback={<CardSkeleton lines={5} />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
