import { useState } from 'react'
import { Download, Eye, LoaderCircle, X } from 'lucide-react'
import { downloadReportPdf } from '../../services/reportService'

const DEFAULT_OPTIONS = {
  include_article: true,
  include_prediction: true,
  include_confidence_chart: true,
  include_model_info: true,
  include_model_metrics: true,
  include_news_evidence: true,
  include_explanation: true,
  include_metadata: true,
}

function DownloadReportButton({
  snapshotId,
  verificationId,
  filters,
  analytics = false,
  reportType = 'verification',
  options,
  label = 'Download PDF Report',
  className = 'secondary-button',
}) {
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [optionsState, setOptionsState] = useState({
    ...DEFAULT_OPTIONS,
    ...(options || {}),
  })

  function openModal() {
    if (loading) return
    if (!analytics && !snapshotId && !verificationId) {
      setError('No verification result or saved verification is available.')
      return
    }
    setError('')
    setMessage('')
    setModalOpen(true)
  }

  async function generate(action) {
    if (loading) return
    const previewWindow = action === 'preview'
      ? window.open('about:blank', '_blank', 'noopener,noreferrer')
      : null
    setLoading(true)
    setError('')
    setMessage('')
    try {
      const result = await downloadReportPdf(
        analytics ? '/api/reports/analytics' : '/api/reports/generate',
        analytics
          ? filters
          : {
              snapshot_id: snapshotId || undefined,
              verification_id: verificationId || undefined,
              report_type: reportType,
              options: optionsState,
            },
      )
      if (action === 'preview') {
        if (previewWindow) {
          previewWindow.location.href = result.url
          window.setTimeout(() => URL.revokeObjectURL(result.url), 30000)
        } else {
          URL.revokeObjectURL(result.url)
          setError('The browser blocked the PDF preview window.')
        }
      } else {
        const link = document.createElement('a')
        link.href = result.url
        link.download = `FACTORA_Report_${Date.now()}.pdf`
        document.body.appendChild(link)
        link.click()
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(result.url), 1000)
        setMessage('PDF download started.')
      }
      setModalOpen(false)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="report-download">
      <button type="button" className={className} onClick={openModal} disabled={loading}>
        {loading ? <LoaderCircle className="spin" size={16} /> : <Download size={16} />}
        {loading ? 'Generating PDF...' : label}
      </button>
      {message && <p className="success-banner" role="status">{message}</p>}
      {error && <p className="error-banner" role="alert">{error}</p>}
      {modalOpen && (
        <div className="report-modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setModalOpen(false)
        }}>
          <section className="report-modal" role="dialog" aria-modal="true" aria-labelledby="report-options-title">
            <header>
              <div>
                <p className="eyebrow">PDF report options</p>
                <h2 id="report-options-title">Configure report</h2>
              </div>
              <button type="button" className="report-modal-close" aria-label="Close report options" onClick={() => setModalOpen(false)}>
                <X size={18} />
              </button>
            </header>
            <div className="report-option-grid">
              {[
                ['include_article', 'Submitted article/excerpt'],
                ['include_prediction', 'AI prediction details'],
                ['include_confidence_chart', 'Confidence chart'],
                ['include_model_info', 'Model information'],
                ['include_model_metrics', 'Model evaluation metrics'],
                ['include_news_evidence', 'News evidence'],
                ['include_explanation', 'Explainable AI results'],
                ['include_metadata', 'Verification metadata'],
              ].map(([key, labelText]) => (
                <label key={key}>
                  <input
                    type="checkbox"
                    checked={optionsState[key]}
                    onChange={(event) => setOptionsState((current) => ({
                      ...current,
                      [key]: event.target.checked,
                    }))}
                  />
                  {labelText}
                </label>
              ))}
            </div>
            <p className="report-modal-note">
              The mandatory FACTORA disclaimer remains included in every report.
              Article content follows existing privacy preferences.
            </p>
            <div className="report-modal-actions">
              <button type="button" className="secondary-button" onClick={() => generate('preview')} disabled={loading}>
                <Eye size={16} /> Preview
              </button>
              <button type="button" className="primary-button" onClick={() => generate('download')} disabled={loading}>
                {loading ? <LoaderCircle className="spin" size={16} /> : <Download size={16} />}
                {loading ? 'Generating...' : 'Download PDF'}
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}

export default DownloadReportButton
