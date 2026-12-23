import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'

function BookmarksPage() {
  const [records, setRecords] = useState([])
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')

  async function load() {
    try {
      const response = await api.history({
        bookmarked: 'true',
        page: 1,
        page_size: 100,
        sort: 'newest',
      })
      setRecords(response.records || [])
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  useEffect(() => {
    let active = true
    api.history({
      bookmarked: 'true',
      page: 1,
      page_size: 100,
      sort: 'newest',
    })
      .then((response) => {
        if (active) setRecords(response.records || [])
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
    return () => {
      active = false
    }
  }, [])

  async function remove(verificationId) {
    try {
      await api.bookmark(verificationId, false)
      await load()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <div className="bookmarks-page">
      <header className="page-heading">
        <span className="eyebrow">Saved verification records</span>
        <h1>Bookmarks</h1>
      </header>
      {error && <p className="error-banner">{error}</p>}
      <input
        aria-label="Search bookmarks"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Search bookmarked headlines"
      />
      {!records.filter((record) =>
        record.headline?.toLowerCase().includes(query.toLowerCase()),
      ).length && <p>No bookmarked verifications were found.</p>}
      <div className="history-table">
        {records.filter((record) =>
          record.headline?.toLowerCase().includes(query.toLowerCase()),
        ).map((record) => (
          <article className="history-card" key={record.verification_id}>
            <h2>{record.headline}</h2>
            <p>{record.prediction?.classification} · {record.prediction?.actual_model}</p>
            <div className="history-actions">
              <Link to={`/history/${record.verification_id}`}>View details</Link>
              <button type="button" onClick={() => remove(record.verification_id)}>
                Remove bookmark
              </button>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}

export default BookmarksPage
