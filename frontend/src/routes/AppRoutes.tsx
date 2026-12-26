import { lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from '../components/ProtectedRoute'
import { AppLayout } from '../layouts/AppLayout'
import { LoginPage, RegisterPage } from '../pages/AuthPages'

// Route-level code splitting keeps the initial JS bundle small.
const DashboardPage = lazy(() =>
  import('../pages/DashboardPage').then((m) => ({ default: m.DashboardPage })),
)
const OrganizationsPage = lazy(() =>
  import('../pages/OrganizationsPage').then((m) => ({ default: m.OrganizationsPage })),
)
const WorkspacesPage = lazy(() =>
  import('../pages/WorkspacesPage').then((m) => ({ default: m.WorkspacesPage })),
)
const ProfilesPage = lazy(() =>
  import('../pages/ProfilesPage').then((m) => ({ default: m.ProfilesPage })),
)
const CampaignsPage = lazy(() =>
  import('../pages/CampaignsPage').then((m) => ({ default: m.CampaignsPage })),
)
const CampaignDetailPage = lazy(() =>
  import('../pages/CampaignDetailPage').then((m) => ({ default: m.CampaignDetailPage })),
)
const WorkflowsPage = lazy(() =>
  import('../pages/WorkflowsPage').then((m) => ({ default: m.WorkflowsPage })),
)
const AgentsPage = lazy(() =>
  import('../pages/AgentsPage').then((m) => ({ default: m.AgentsPage })),
)
const ApprovalsPage = lazy(() =>
  import('../pages/ApprovalsPage').then((m) => ({ default: m.ApprovalsPage })),
)
const AssetsPage = lazy(() =>
  import('../pages/AssetsPage').then((m) => ({ default: m.AssetsPage })),
)
const AuditLogsPage = lazy(() =>
  import('../pages/AuditLogsPage').then((m) => ({ default: m.AuditLogsPage })),
)
const SettingsPage = lazy(() =>
  import('../pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
)

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/organizations" element={<OrganizationsPage />} />
          <Route path="/workspaces" element={<WorkspacesPage />} />
          <Route path="/profiles" element={<ProfilesPage />} />
          <Route path="/campaigns" element={<CampaignsPage />} />
          <Route path="/campaigns/:campaignId" element={<CampaignDetailPage />} />
          <Route path="/workflows" element={<WorkflowsPage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="/assets" element={<AssetsPage />} />
          <Route path="/audit" element={<AuditLogsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
