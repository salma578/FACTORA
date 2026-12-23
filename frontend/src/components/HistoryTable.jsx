import DownloadReportButton from './reports/DownloadReportButton'

function HistoryTable({ records, onDetails, onBookmark, onDelete }) {
  if (!records.length) {
    return <p>No saved verification history was found.</p>
  }
  return (
    <div className="history-table">
      {records.map((record) => (
        <article className="history-card" key={record.verification_id}>
          <h3>{record.headline || 'Saved verification'}</h3>
          <p>
            {record.prediction?.classification} ·{' '}
            {record.prediction?.actual_model}
          </p>
          <small>
            Confidence: {record.prediction?.confidence?.toFixed(3)} ·{' '}
            {record.created_at}
          </small>
          <div className="history-actions">
            <button type="button" onClick={() => onDetails(record.verification_id)}>
              Details
            </button>
            <button
              type="button"
              onClick={() =>
                onBookmark(record.verification_id, !record.is_bookmarked)
              }
            >
              {record.is_bookmarked ? 'Unbookmark' : 'Bookmark'}
            </button>
            <button
              type="button"
              className="danger"
              onClick={() => onDelete(record.verification_id)}
            >
              Delete
            </button>
            <DownloadReportButton
              verificationId={record.verification_id}
              label="PDF"
              className="secondary-button"
            />
          </div>
        </article>
      ))}
    </div>
  )
}

export default HistoryTable
