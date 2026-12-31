import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { AlertCircle, Clipboard, Eraser, LoaderCircle } from 'lucide-react'
import ExplanationPanel from '../components/ExplanationPanel'
import LinguisticAnalysis from '../components/LinguisticAnalysis'
import { api } from '../services/api'
import DownloadReportButton from '../components/reports/DownloadReportButton'

const DEMO_HEADLINE =
  'City council announces a new public transport development plan'
const DEMO_ARTICLE =
  'The council said the proposal was reviewed at a public meeting and will be published for community feedback.'

function VerifyNewsPage() {
  const location = useLocation()
  const storedPreferences = (() => {
    try {
      return JSON.parse(localStorage.getItem('factora-preferences')) || {}
    } catch {
      return {}
    }
  })()
  const [headline, setHeadline] = useState(location.state?.headline || '')
  const [article, setArticle] = useState(location.state?.article || '')
  const [model, setModel] = useState(
    location.state?.model || storedPreferences.defaultModel || 'auto',
  )
  const [models, setModels] = useState([])
  const [includeExplanation, setIncludeExplanation] = useState(true)
  const [retrieveNews, setRetrieveNews] = useState(true)
  const [explanationMethod, setExplanationMethod] = useState(
    storedPreferences.explanation || 'auto',
  )
  const [saveHistory, setSaveHistory] = useState(
    storedPreferences.saveHistory !== false,
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [linguistic, setLinguistic] = useState(null)
  const [elapsed, setElapsed] = useState(0)
  const controllerRef = useRef(null)

  useEffect(() => {
    api.models().then((response) => setModels(response.models || [])).catch(() => undefined)
  }, [])

  useEffect(() => {
    if (!loading) return undefined
    const interval = window.setInterval(() => setElapsed((value) => value + 1), 1000)
    return () => window.clearInterval(interval)
  }, [loading])

  async function submit(event) {
    event.preventDefault()
    if (!headline.trim() && !article.trim()) {
      setError('Enter a headline, article, or both.')
      return
    }
    setLoading(true)
    setError('')
    setResult(null)
    setLinguistic(null)
    setElapsed(0)
    controllerRef.current = new AbortController()
    try {
      const payload = await api.verify(
        {
          headline,
          article,
          model,
          language: 'en',
          max_results: 10,
          retrieve_news: retrieveNews,
          include_explanation: includeExplanation,
          explanation_method: explanationMethod,
          save_history: saveHistory,
          allow_duplicate: false,
        },
        controllerRef.current.signal,
      )
      setResult(payload)
      if (includeExplanation && payload.explanation) {
        try {
          const analysis = await api.analyzeText({ headline, article })
          setLinguistic(analysis.analysis)
        } catch {
          setLinguistic(null)
        }
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function pasteClipboard() {
    try {
      setArticle(await navigator.clipboard.readText())
    } catch {
      setError('Clipboard access was denied. Paste text into the field manually.')
    }
  }

  function cancelRequest() {
    controllerRef.current?.abort()
  }

  return (
    <div className="verify-page">
      <header className="page-heading">
        <span className="eyebrow">News verification workspace</span>
        <h1>Analyze a news claim</h1>
        <p>Generate an AI prediction, retrieve available evidence and inspect explanations.</p>
      </header>

      <div className="verify-layout">
        <form className="verify-form panel" onSubmit={submit}>
          <label htmlFor="headline">Headline</label>
          <input
            id="headline"
            value={headline}
            maxLength="10000"
            onChange={(event) => setHeadline(event.target.value)}
            placeholder="Enter a news headline"
          />
          <div className="field-meta">
            <span>{headline.length} characters</span>
            <button type="button" onClick={() => setHeadline(DEMO_HEADLINE)}>
              Use example
            </button>
          </div>

          <label htmlFor="article">Article or claim</label>
          <textarea
            id="article"
            value={article}
            maxLength="10000"
            onChange={(event) => setArticle(event.target.value)}
            placeholder="Paste a complete article or claim"
            rows="8"
          />
          <div className="field-meta">
            <span>{article.length} characters</span>
            <button type="button" onClick={pasteClipboard}>
              <Clipboard size={16} /> Paste
            </button>
            <button type="button" onClick={() => setArticle(DEMO_ARTICLE)}>
              Use example article
            </button>
          </div>

          <label htmlFor="model">AI model</label>
          <select id="model" value={model} onChange={(event) => setModel(event.target.value)}>
            <option value="auto">Automatic validation-selected model</option>
            {models.filter((item) => item.available).map((item) => (
              <option key={item.id} value={item.id}>{item.display_name}</option>
            ))}
          </select>

          <div className="option-row">
            <label>
              <input
                type="checkbox"
                checked={includeExplanation}
                onChange={(event) => setIncludeExplanation(event.target.checked)}
              />
              Generate explanation
            </label>
            <label>
              Explanation method
              <select
                value={explanationMethod}
                onChange={(event) =>
                  setExplanationMethod(event.target.value)
                }
              >
                <option value="auto">Automatic</option>
                <option value="direct">Direct</option>
                <option value="lime">LIME</option>
                <option value="occlusion">DistilBERT occlusion</option>
              </select>
            </label>
            <label>
              <input
                type="checkbox"
                checked={saveHistory}
                onChange={(event) => setSaveHistory(event.target.checked)}
              />
              Save verification history
            </label>
            <label>
              <input
                type="checkbox"
                checked={retrieveNews}
                onChange={(event) =>
                  setRetrieveNews(event.target.checked)
                }
              />
              Retrieve related news
            </label>
          </div>

          <div className="form-actions">
            <button className="primary-button" type="submit" disabled={loading}>
              {loading ? <LoaderCircle className="spin" /> : null}
              {loading ? `Analyzing... ${elapsed}s` : 'Analyze and Verify'}
            </button>
            {loading && (
              <button type="button" onClick={cancelRequest}>Cancel</button>
            )}
            <button
              type="button"
              onClick={() => {
                setHeadline('')
                setArticle('')
                setError('')
                setResult(null)
              }}
            >
              <Eraser size={16} /> Clear
            </button>
          </div>
          {error && <p className="error-banner"><AlertCircle /> {error}</p>}
        </form>

        <aside className="analysis-sidebar panel">
          <h2>What FACTORA analyzes</h2>
          <ul>
            <li>Available AI model prediction</li>
            <li>Live News API coverage</li>
            <li>Heuristic relevance and evidence status</li>
            <li>On-demand explanation when supported</li>
          </ul>
          <p>
            AI confidence and article relevance are not factual certainty.
          </p>
        </aside>
      </div>

      {result && (
        <section className="results-section">
          <div className="result-header">
            <div>
              <span className="eyebrow">Actual backend result</span>
              <h2>{result.ai_prediction?.replaceAll('_', ' ')}</h2>
              <p>Model: {result.actual_model}</p>
            </div>
            <div className="result-actions">
              <div className="confidence-ring">
                <strong>{Math.round(result.ai_confidence * 100)}%</strong>
                <span>model confidence</span>
              </div>
              <DownloadReportButton
                snapshotId={result.report_snapshot_id}
                verificationId={result.verification_id}
                reportType="detailed"
              />
            </div>
          </div>
          <div className="probability-bar">
            <span
              className="fake"
              style={{ width: `${result.fake_news_probability * 100}%` }}
            />
            <span
              className="real"
              style={{ width: `${result.real_news_probability * 100}%` }}
            />
          </div>
          <p className="disclaimer">
            This is a model classification, not a definitive fact-check.
          </p>
          <div className="evidence-summary">
            <h3>Evidence status: {result.evidence_status}</h3>
            <p>{result.verification_summary}</p>
            <span>
              {result.number_of_relevant_articles} relevant article(s) ·{' '}
              {result.number_of_distinct_sources} source(s)
            </span>
          </div>
          {result.news_api_availability?.provider_attribution && (
            <p className="news-attribution">
              News metadata provided by{' '}
              <a
                href={result.news_api_availability.provider_attribution.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                {result.news_api_availability.provider_attribution.name}
              </a>
              .
            </p>
          )}

          {result.retrieved_articles?.length > 0 && (
            <div className="news-card-grid">
              {result.retrieved_articles.map((item) => (
                <article className="news-card" key={item.url}>
                  <h3>{item.title || 'Untitled article'}</h3>
                  <p>{item.description || 'No description available.'}</p>
                  <small>
                    {item.source_name} · {item.published_at}
                    {item.date_source ? ` · ${item.date_source}` : ''}
                  </small>
                  <span>Relevance: {Math.round(item.relevance_score * 100)}%</span>
                  {item.url && (
                    <a href={item.url} target="_blank" rel="noopener noreferrer">
                      Read original article
                    </a>
                  )}
                </article>
              ))}
            </div>
          )}
          {result.explanation && (
            <ExplanationPanel explanation={result.explanation} />
          )}
          {linguistic && <LinguisticAnalysis analysis={linguistic} />}
          {result.history_saved !== undefined && (
            <p className={result.history_saved ? 'success-banner' : 'warning-banner'}>
              {result.history_saved
                ? `Saved to history: ${result.verification_id}`
                : result.history_warning}
            </p>
          )}
        </section>
      )}
    </div>
  )
}

export default VerifyNewsPage
