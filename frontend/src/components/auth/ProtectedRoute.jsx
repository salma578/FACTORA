import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'

export function ProtectedRoute({ admin = false }) {
  const { user, loading, authError, refresh } = useAuth()
  const location = useLocation()
  if (loading) return <div className="route-loading">Loading account...</div>
  if (authError && !user) {
    return (
      <section className="auth-page">
        <div className="auth-card panel">
          <p className="error-banner" role="alert">{authError}</p>
          <button className="primary-button" type="button" onClick={refresh}>
            Retry account check
          </button>
        </div>
      </section>
    )
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (admin && user.role !== 'admin') return <Navigate to="/dashboard" replace />
  return <Outlet />
}
