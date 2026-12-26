import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../app/AuthContext'
import { CardSkeleton } from './ui/Feedback'

export function ProtectedRoute() {
  const { isAuthenticated, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-md space-y-4">
          <div className="flex items-center justify-center gap-2 text-sm font-medium text-slate-300">
            <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-400" />
            Restoring MarketPilot AI session…
          </div>
          <CardSkeleton lines={3} />
        </div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return <Outlet />
}
