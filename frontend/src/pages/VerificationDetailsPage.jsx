import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import FeedbackForm from '../components/FeedbackForm'
import { api } from '../services/api'
import DownloadReportButton from '../components/reports/DownloadReportButton'

function VerificationDetailsPage() {
  const { verificationId } = useParams()
  const [record, setRecord] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.historyDetails(verificationId)
      .then(setRecord)
      .catch((requestError) => setError(requestError.message))
  }, [verificationId])

  async function bookmark() {
    try {
      await api.bookmark(verificationId, !record.is_bookmarked)
      setRecord(await api.historyDetails(verificationId))
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  if (error) {
    return <p className="error-banner">{error}</p>
  }
  if (!record) {
    return <p>Loading verification details...</p>
  }

  return (
    <div className="details-page">
      <Link to="/history">Back to history</Link>
      <Link
        to="/verify"
        state={{ headline: record.headline, article: record.article_preview || '' }}
      >
        Re-verify with current evidence
      </Link>
      <header className="page-heading">
        <span className="eyebrow">Saved verification</span>
        <h1>{record.headline}</h1>
      </header>
      <section className="details-grid">
        <article className="panel">
          <h2>AI prediction</h2>
          <p>{record.prediction?.classification}</p>
          <p>Model: {record.prediction?.actual_model}</p>
          <p>Confidence: {record.prediction?.confidence}</p>
          <p>Fallback: {record.prediction?.fallback_used ? 'Yes' : 'No'}</p>
        </article>
        <article className="panel">
          <h2>News evidence</h2>
          <p>Status: {record.news_verification?.status}</p>
          <p>Sources: {record.news_verification?.source_count}</p>
          {(record.news_verification?.related_articles || []).map((item) => (
            <a key={item.url} href={item.url} target="_blank" rel="noopener noreferrer">
              {item.title}
            </a>
          ))}
        </article>
        <article className="panel">
          <h2>Explanation</h2>
          {record.explanation ? (
            <>
              <p>Method: {record.explanation.method}</p>
              <p>{record.explanation.summary}</p>
            </>
          ) : (
            <p>No explanation was stored.</p>
          )}
        </article>
      </section>
      <button type="button" onClick={bookmark}>
        {record.is_bookmarked ? 'Unbookmark' : 'Bookmark'}
      </button>
      <DownloadReportButton
        verificationId={verificationId}
        reportType="detailed"
      />
      <FeedbackForm verificationId={verificationId} />
    </div>
  )
}

export default VerificationDetailsPage
