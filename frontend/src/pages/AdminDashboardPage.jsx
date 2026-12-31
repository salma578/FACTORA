import { useCallback, useEffect, useState } from 'react'
import { authRequest } from '../services/authService'

function AdminDashboardPage() {
  const [users, setUsers] = useState([])
  const [overview, setOverview] = useState(null)
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('all')
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const search = new URLSearchParams({ page_size: '100', query, status })
      const [payload, summary] = await Promise.all([
        authRequest(`/api/admin/users?${search}`),
        authRequest('/api/admin/overview'),
      ])
      setUsers(payload.users || [])
      setOverview(summary)
      setError('')
    } catch (requestError) {
      setError(requestError.message)
    }
  }, [query, status])

  useEffect(() => {
    load()
  }, [load])

  async function setActive(userId, isActive) {
    try {
      await authRequest(`/api/admin/users/${userId}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: isActive }),
      })
      await load()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <section>
      <header className="page-heading"><span className="eyebrow">Administration</span><h1>Admin dashboard</h1></header>
      {error && <p className="error-banner" role="alert">{error}</p>}
      {overview && (
        <>
          <div className="dashboard-grid">
            {[
              ['Registered users', overview.registered_users],
              ['Active users', overview.active_users],
              ['Disabled accounts', overview.disabled_users],
              ['Verification records', overview.total_verifications],
            ].map(([label, value]) => (
              <article className="panel" key={label}><p>{label}</p><strong>{value}</strong></article>
            ))}
          </div>
          <section className="panel">
            <h2>Aggregate predictions</h2>
            <p>Potentially real: {overview.potentially_real_predictions}</p>
            <p>Potentially fake: {overview.potentially_fake_predictions}</p>
            <h3>Model usage</h3>
            {Object.entries(overview.model_usage || {}).map(([model, count]) => (
              <p key={model}>{model}: {count}</p>
            ))}
            <h3>System status</h3>
            <p>Backend: {overview.system_status.backend}</p>
            <p>Database: {overview.system_status.database}</p>
            <p>News provider: {overview.system_status.news_provider}</p>
            <p>News retrieval: {overview.system_status.news_api}</p>
            <p>Available models: {overview.system_status.models.join(', ') || 'None'}</p>
          </section>
        </>
      )}
      <div className="admin-table panel">
        <label>
          Search accounts
          <input value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <label>
          Account status
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="all">All accounts</option>
            <option value="active">Active</option>
            <option value="disabled">Disabled</option>
          </select>
        </label>
        {users.map((user) => (
          <article key={user.id}>
            <strong>{user.full_name}</strong>
            <span>{user.email}</span>
            <span>{user.role}</span>
            <button type="button" className="secondary-button" onClick={() => setActive(user.id, !user.is_active)}>
              {user.is_active ? 'Deactivate' : 'Activate'}
            </button>
          </article>
        ))}
      </div>
    </section>
  )
}

export default AdminDashboardPage
