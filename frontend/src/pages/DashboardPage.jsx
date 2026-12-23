import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'

function DashboardPage() {
  const { user } = useAuth()
  const [stats, setStats] = useState(null)
  const [recent, setRecent] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      api.historyStatistics(),
      api.history({ page: 1, page_size: 5, sort: 'newest' }),
    ])
      .then(([statistics, history]) => {
        setStats(statistics)
        setRecent(history.records || [])
        setError('')
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false))
  }, [])

  return (
    <section className="dashboard-page">
      <header className="page-heading">
        <span className="eyebrow">Personal dashboard</span>
        <h1>Welcome, {user?.full_name}</h1>
      </header>
      {error && <p className="error-banner" role="alert">{error}</p>}
      <div className="dashboard-grid">
        {[
          ['Total analyses', stats?.total_verifications],
          ['Potentially real', stats?.potentially_real_predictions],
          ['Potentially fake', stats?.potentially_fake_predictions],
          ['Average confidence', stats?.average_model_confidence == null
            ? null
            : `${(stats.average_model_confidence * 100).toFixed(1)}%`],
          ['Bookmarks', stats?.bookmarked_records],
        ].map(([label, value]) => (
          <article className="panel" key={label}>
            <p>{label}</p>
            <strong>{loading ? '…' : value ?? (error ? '—' : 0)}</strong>
          </article>
        ))}
      </div>
      <Link className="primary-button" to="/verify">Analyze news</Link>
      <section className="panel dashboard-recent">
        <div className="page-heading">
          <h2>Recent verification activity</h2>
          <Link to="/history">View history</Link>
        </div>
        {loading ? <p>Loading recent activity...</p>
          : error ? <p>Recent activity is unavailable.</p>
            : recent.length === 0 ? <p>No verifications yet. Analyze an article to get started.</p>
              : recent.map((record) => (
                <Link
                  className="dashboard-recent-item"
                  key={record.verification_id}
                  to={`/history/${encodeURIComponent(record.verification_id)}`}
                >
                  <span>{record.headline || 'Untitled verification'}</span>
                  <span>{record.prediction?.classification?.replaceAll('_', ' ')}</span>
                </Link>
              ))}
      </section>
    </section>
  )
}

export default DashboardPage
