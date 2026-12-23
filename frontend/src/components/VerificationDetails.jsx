import FeedbackForm from './FeedbackForm'
import DownloadReportButton from './reports/DownloadReportButton'

function VerificationDetails({ record, onClose, onBookmark, onDelete }) {
  if (!record) {
    return null
  }
  return (
    <section className="verification-details">
      <button type="button" onClick={onClose}>Close details</button>
      <h2>{record.headline || 'Saved verification'}</h2>
      <p>Prediction: {record.prediction?.classification}</p>
      <p>Model: {record.prediction?.actual_model}</p>
      <p>Confidence: {record.prediction?.confidence}</p>
      <p>Evidence: {record.news_verification?.status}</p>
      {record.article_preview && (
        <p>Article preview: {record.article_preview}</p>
      )}
      {record.explanation && (
        <div>
          <h3>Explanation</h3>
          <p>{record.explanation.summary}</p>
          <p>Method: {record.explanation.method}</p>
        </div>
      )}
      <button
        type="button"
        onClick={() =>
          onBookmark(record.verification_id, !record.is_bookmarked)
        }
      >
        {record.is_bookmarked ? 'Unbookmark' : 'Bookmark'}
      </button>
      <DownloadReportButton
        verificationId={record.verification_id}
        reportType="detailed"
      />
      <button
        type="button"
        className="danger"
        onClick={() => onDelete(record.verification_id)}
      >
        Delete
      </button>
      <FeedbackForm
        verificationId={record.verification_id}
        onSaved={() => undefined}
      />
    </section>
  )
}

export default VerificationDetails
