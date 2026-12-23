import { useEffect, useState } from 'react'
import DatabaseStatus from '../components/DatabaseStatus'
import HistoryFilters from '../components/HistoryFilters'
import HistoryPagination from '../components/HistoryPagination'
import HistoryTable from '../components/HistoryTable'
import VerificationDetails from '../components/VerificationDetails'
import {
  deleteHistoryRecord,
  getDatabaseStatus,
  getHistory,
  getHistoryDetails,
  setBookmark,
} from '../services/historyApi'

function HistoryPage({ onClose = () => undefined }) {
  const [filters, setFilters] = useState({
    query: '',
    prediction: '',
    model: '',
    sort: 'newest',
    bookmarked: '',
    date_from: '',
    date_to: '',
  })
  const [page, setPage] = useState(1)
  const [history, setHistory] = useState({
    records: [],
    total_pages: 0,
  })
  const [databaseStatus, setDatabaseStatus] = useState(null)
  const [details, setDetails] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [historyResponse, statusResponse] = await Promise.all([
        getHistory({ ...filters, page, page_size: 20 }),
        getDatabaseStatus(),
      ])
      setHistory(historyResponse)
      setDatabaseStatus(statusResponse)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    Promise.all([
      getHistory({ ...filters, page, page_size: 20 }),
      getDatabaseStatus(),
    ])
      .then(([historyResponse, statusResponse]) => {
        if (active) {
          setHistory(historyResponse)
          setDatabaseStatus(statusResponse)
          setLoading(false)
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message)
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [page, filters])

  function updateFilters(update) {
    setPage(1)
    setLoading(true)
    setFilters((current) => ({ ...current, ...update }))
  }

  function changePage(nextPage) {
    setLoading(true)
    setPage(nextPage)
  }

  async function openDetails(verificationId) {
    try {
      setDetails(await getHistoryDetails(verificationId))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function bookmark(verificationId, isBookmarked) {
    try {
      await setBookmark(verificationId, isBookmarked)
      await load()
      if (details?.verification_id === verificationId) {
        setDetails(await getHistoryDetails(verificationId))
      }
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function remove(verificationId) {
    if (!window.confirm('Delete this verification record?')) {
      return
    }
    try {
      await deleteHistoryRecord(verificationId)
      setDetails(null)
      await load()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <div className="history-page">
      <button type="button" onClick={onClose}>Back to verification</button>
      <h1>Verification History</h1>
      <DatabaseStatus status={databaseStatus} />
      <HistoryFilters filters={filters} onChange={updateFilters} />
      {loading && <p>Loading history...</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <HistoryTable
        records={history.records}
        onDetails={openDetails}
        onBookmark={bookmark}
        onDelete={remove}
      />
      <HistoryPagination
        page={page}
        totalPages={history.total_pages}
        onPage={changePage}
      />
      <VerificationDetails
        record={details}
        onClose={() => setDetails(null)}
        onBookmark={bookmark}
        onDelete={remove}
      />
    </div>
  )
}

export default HistoryPage
