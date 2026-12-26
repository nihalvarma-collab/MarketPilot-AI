import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { STORAGE_KEYS } from '../lib/constants'
import { authApi } from '../services/api'
import {
  refreshAccessToken,
  registerAuthClearedHandler,
  setAccessToken,
} from '../services/apiClient'
import type {
  LoginRequest,
  OrganizationMembershipSummary,
  RegisterRequest,
  Role,
  UserSummary,
  WorkspaceMembershipSummary,
} from '../types/api'

interface AuthContextValue {
  user: UserSummary | null
  memberships: OrganizationMembershipSummary[]
  activeOrg: OrganizationMembershipSummary | null
  activeWorkspace: WorkspaceMembershipSummary | null
  activeRole: Role | null
  isLoading: boolean
  isAuthenticated: boolean
  login: (payload: LoginRequest) => Promise<void>
  register: (payload: RegisterRequest) => Promise<void>
  logout: () => Promise<void>
  refreshMe: () => Promise<void>
  selectOrg: (orgId: string) => void
  selectWorkspace: (workspaceId: string) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function readStoredId(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStoredId(key: string, value: string | null): void {
  try {
    if (value) {
      window.localStorage.setItem(key, value)
    } else {
      window.localStorage.removeItem(key)
    }
  } catch {
    // Ignore storage failures (e.g. private mode restrictions).
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<UserSummary | null>(null)
  const [memberships, setMemberships] = useState<OrganizationMembershipSummary[]>([])
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(() =>
    readStoredId(STORAGE_KEYS.selectedOrgId),
  )
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<string | null>(() =>
    readStoredId(STORAGE_KEYS.selectedWorkspaceId),
  )
  const [isLoading, setIsLoading] = useState(true)

  const clearSessionState = useCallback(() => {
    setAccessToken(null)
    setUser(null)
    setMemberships([])
    queryClient.clear()
  }, [queryClient])

  const reconcileSelection = useCallback(
    (
      list: OrganizationMembershipSummary[],
      preferredOrgId?: string | null,
      preferredWsId?: string | null,
    ) => {
      if (list.length === 0) {
        setSelectedOrgId(null)
        setSelectedWorkspaceId(null)
        writeStoredId(STORAGE_KEYS.selectedOrgId, null)
        writeStoredId(STORAGE_KEYS.selectedWorkspaceId, null)
        return
      }
      const orgCandidate = preferredOrgId ?? readStoredId(STORAGE_KEYS.selectedOrgId)
      const org = list.find((m) => m.organization_id === orgCandidate) ?? list[0]
      const wsCandidate = preferredWsId ?? readStoredId(STORAGE_KEYS.selectedWorkspaceId)
      const ws = org.workspaces.find((w) => w.id === wsCandidate) ?? org.workspaces[0] ?? null

      setSelectedOrgId(org.organization_id)
      writeStoredId(STORAGE_KEYS.selectedOrgId, org.organization_id)
      setSelectedWorkspaceId(ws?.id ?? null)
      writeStoredId(STORAGE_KEYS.selectedWorkspaceId, ws?.id ?? null)
    },
    [],
  )

  const loadMe = useCallback(
    async (preferredOrgId?: string | null, preferredWsId?: string | null) => {
      const me = await authApi.me()
      setUser(me.user)
      setMemberships(me.memberships)
      reconcileSelection(me.memberships, preferredOrgId, preferredWsId)
    },
    [reconcileSelection],
  )

  useEffect(() => {
    registerAuthClearedHandler(() => {
      clearSessionState()
    })
    return () => registerAuthClearedHandler(null)
  }, [clearSessionState])

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        // Attempt silent session recovery via HttpOnly refresh cookie.
        const token = await refreshAccessToken()
        if (token && active) {
          await loadMe()
        }
      } catch {
        if (active) clearSessionState()
      } finally {
        if (active) setIsLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [clearSessionState, loadMe])

  const login = useCallback(
    async (payload: LoginRequest) => {
      const auth = await authApi.login(payload)
      setAccessToken(auth.token.access_token)
      queryClient.clear()
      await loadMe(auth.organization_id, auth.workspace_id)
    },
    [loadMe, queryClient],
  )

  const register = useCallback(
    async (payload: RegisterRequest) => {
      const auth = await authApi.register(payload)
      setAccessToken(auth.token.access_token)
      queryClient.clear()
      await loadMe(auth.organization_id, auth.workspace_id)
    },
    [loadMe, queryClient],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // Clear local session regardless of backend logout error.
    } finally {
      clearSessionState()
    }
  }, [clearSessionState])

  const refreshMe = useCallback(async () => {
    await loadMe(selectedOrgId, selectedWorkspaceId)
  }, [loadMe, selectedOrgId, selectedWorkspaceId])

  const selectOrg = useCallback(
    (orgId: string) => {
      const org = memberships.find((m) => m.organization_id === orgId)
      if (!org) return
      setSelectedOrgId(org.organization_id)
      writeStoredId(STORAGE_KEYS.selectedOrgId, org.organization_id)
      const firstWs = org.workspaces[0] ?? null
      setSelectedWorkspaceId(firstWs?.id ?? null)
      writeStoredId(STORAGE_KEYS.selectedWorkspaceId, firstWs?.id ?? null)
      queryClient.invalidateQueries()
    },
    [memberships, queryClient],
  )

  const selectWorkspace = useCallback(
    (workspaceId: string) => {
      for (const org of memberships) {
        const ws = org.workspaces.find((w) => w.id === workspaceId)
        if (ws) {
          setSelectedOrgId(org.organization_id)
          writeStoredId(STORAGE_KEYS.selectedOrgId, org.organization_id)
          setSelectedWorkspaceId(ws.id)
          writeStoredId(STORAGE_KEYS.selectedWorkspaceId, ws.id)
          queryClient.invalidateQueries()
          return
        }
      }
    },
    [memberships, queryClient],
  )

  const activeOrg = useMemo(() => {
    if (memberships.length === 0) return null
    return memberships.find((m) => m.organization_id === selectedOrgId) ?? memberships[0]
  }, [memberships, selectedOrgId])

  const activeWorkspace = useMemo(() => {
    if (!activeOrg || activeOrg.workspaces.length === 0) return null
    return (
      activeOrg.workspaces.find((w) => w.id === selectedWorkspaceId) ??
      activeOrg.workspaces[0]
    )
  }, [activeOrg, selectedWorkspaceId])

  const activeRole = activeOrg?.role ?? null

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      memberships,
      activeOrg,
      activeWorkspace,
      activeRole,
      isLoading,
      isAuthenticated: user !== null,
      login,
      register,
      logout,
      refreshMe,
      selectOrg,
      selectWorkspace,
    }),
    [
      user,
      memberships,
      activeOrg,
      activeWorkspace,
      activeRole,
      isLoading,
      login,
      register,
      logout,
      refreshMe,
      selectOrg,
      selectWorkspace,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
