import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  Bookmark,
  BrainCircuit,
  Clock3,
  Database,
  Download,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ThumbsUp,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { getAnalytics, analyticsExportUrl } from '../services/analyticsService'
import DownloadReportButton from '../components/reports/DownloadReportButton'

const modelNames = {
  logistic_regression: 'Logistic Regression',
  multinomial_naive_bayes: 'Naive Bayes',
  linear_svm_calibrated: 'Calibrated Linear SVM',
  distilbert: 'DistilBERT',
}

function percent(value) {
  return typeof value === 'number' ? `${(value * 100).toFixed(1)}%` : 'N/A'
}

function formatMs(value) {
  return typeof value === 'number' ? `${(value / 1000).toFixed(2)} s` : 'N/A'
}

function Card({ icon: Icon, title, value, detail }) {
  return (
    <article className="analytics-card">
      <div className="analytics-card-icon"><Icon size={20} /></div>
      <div>
        <p>{title}</p>
        <strong>{value}</strong>
        {detail && <small>{detail}</small>}
      </div>
    </article>
  )
}

function ChartEmpty({ text = 'No analytics data available for this selection.' }) {
  return <div className="chart-empty">{text}</div>
}

function ConfusionMatrix({ model }) {
  const test = model.metrics?.held_out_test
  const validation = model.metrics?.validation
  const metric = test || validation
  const matrix = metric?.confusion_matrix
  if (!Array.isArray(matrix) || matrix.length !== 2 || !matrix.every((row) => row.length === 2)) {
    return (
      <article className="analytics-panel">
        <h2>{model.display_name}</h2>
        <ChartEmpty text="Confusion matrix unavailable." />
      </article>
    )
  }
  return (
    <article className="analytics-panel">
      <h2>{model.display_name}</h2>
      <p className="matrix-split">{test ? 'Held-out test split' : 'Validation split'}</p>
      <div className="confusion-matrix" role="table" aria-label={`${model.display_name} confusion matrix`}>
        <div role="row" className="matrix-row matrix-header">
          <div role="columnheader">Actual \ Predicted</div>
          <div role="columnheader">Potentially fake</div>
          <div role="columnheader">Potentially real</div>
        </div>
        <div role="row" className="matrix-row">
          <div role="rowheader">Potentially fake</div>
          <div role="cell" className="matrix-cell matrix-tn"><strong>{matrix[0][0]}</strong><small>True negative</small></div>
          <div role="cell" className="matrix-cell matrix-fp"><strong>{matrix[0][1]}</strong><small>False positive</small></div>
        </div>
        <div role="row" className="matrix-row">
          <div role="rowheader">Potentially real</div>
          <div role="cell" className="matrix-cell matrix-fn"><strong>{matrix[1][0]}</strong><small>False negative</small></div>
          <div role="cell" className="matrix-cell matrix-tp"><strong>{matrix[1][1]}</strong><small>True positive</small></div>
        </div>
      </div>
      <small>Label 0: potentially_fake. Label 1: potentially_real. Positive class: potentially_real.</small>
    </article>
  )
}

function AnalyticsPage() {
  const [filters, setFilters] = useState({
    range: '30d',
    from: '',
    to: '',
    model: '',
    classification: '',
    bookmarked: false,
    confidenceMin: 0,
    confidenceMax: 1,
    interval: 'daily',
  })
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [updated, setUpdated] = useState(null)

  const load = useCallback(async (signal) => {
    setLoading(true)
    setError('')
    try {
      const payload = await getAnalytics(filters, signal)
      setData(payload)
      setUpdated(new Date())
    } catch (requestError) {
      if (requestError.name !== 'AbortError') setError(requestError.message)
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [filters])

  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(() => load(controller.signal))
    return () => controller.abort()
  }, [load])

  const live = data?.live
  const totals = live?.totals
  const classificationData = useMemo(() => (
    (live?.classifications || [])
      .filter((item) => ['potentially_fake', 'potentially_real'].includes(item._id))
      .map((item) => ({
        name: item._id === 'potentially_fake' ? 'Potentially fake' : 'Potentially real',
        value: item.count,
      }))
  ), [live])
  const modelData = (live?.models || []).map((item) => ({
    name: modelNames[item._id] || item._id || 'Unknown',
    count: item.count,
    confidence: item.avg_confidence ? (item.avg_confidence * 100).toFixed(1) : null,
  }))
  const trendData = (live?.trends || []).map((item) => ({
    date: item._id,
    total: item.total,
    fake: item.fake,
    real: item.real,
  }))
  const confidenceData = (live?.confidence_buckets || []).map((item) => ({
    name: item._id === 'malformed' ? 'Malformed' : `${Math.round(item._id * 100)}%+`,
    count: item.count,
  }))
  const performanceData = (data?.model_performance?.models || []).map((model) => {
    const metric = model.metrics?.held_out_test || model.metrics?.validation
    return {
      name: model.display_name,
      accuracy: typeof metric?.accuracy === 'number' ? metric.accuracy * 100 : null,
      macroF1: typeof metric?.f1_macro === 'number' ? metric.f1_macro * 100 : null,
    }
  })

  function resetFilters() {
    setFilters({
      range: '30d',
      from: '',
      to: '',
      model: '',
      classification: '',
      bookmarked: false,
      confidenceMin: 0,
      confidenceMax: 1,
      interval: 'daily',
    })
  }

  return (
    <section className="analytics-page">
      <header className="analytics-header">
        <div>
          <p className="eyebrow">Factora intelligence</p>
          <h1>Analytics Dashboard</h1>
          <p>Actual saved verification, feedback and model evaluation data.</p>
        </div>
        <div className="analytics-header-actions">
          <button type="button" className="secondary-button" onClick={() => load()}>
            <RefreshCw size={16} /> Refresh
          </button>
          <a className="primary-button" href={analyticsExportUrl(filters)} download>
            <Download size={16} /> Export CSV
          </a>
          <DownloadReportButton
            analytics
            filters={filters}
            label="Export PDF"
            className="primary-button"
          />
        </div>
      </header>

      <div className="analytics-filterbar">
        <label>Period
          <select value={filters.range} onChange={(event) => setFilters((value) => ({ ...value, range: event.target.value }))}>
            <option value="today">Today</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
            <option value="all">All time</option>
            <option value="custom">Custom range</option>
          </select>
        </label>
        {filters.range === 'custom' && (
          <>
            <label>From
              <input type="datetime-local" value={filters.from} onChange={(event) => setFilters((value) => ({ ...value, from: event.target.value }))} />
            </label>
            <label>To
              <input type="datetime-local" value={filters.to} onChange={(event) => setFilters((value) => ({ ...value, to: event.target.value }))} />
            </label>
          </>
        )}
        <label>Model
          <select value={filters.model} onChange={(event) => setFilters((value) => ({ ...value, model: event.target.value }))}>
            <option value="">All models</option>
            {Object.entries(modelNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label>Classification
          <select value={filters.classification} onChange={(event) => setFilters((value) => ({ ...value, classification: event.target.value }))}>
            <option value="">All classifications</option>
            <option value="potentially_fake">Potentially fake</option>
            <option value="potentially_real">Potentially real</option>
          </select>
        </label>
        <label>Trend interval
          <select value={filters.interval} onChange={(event) => setFilters((value) => ({ ...value, interval: event.target.value }))}>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </label>
        <label>Minimum confidence
          <input type="number" min="0" max="1" step="0.05" value={filters.confidenceMin} onChange={(event) => setFilters((value) => ({ ...value, confidenceMin: event.target.value }))} />
        </label>
        <label>Maximum confidence
          <input type="number" min="0" max="1" step="0.05" value={filters.confidenceMax} onChange={(event) => setFilters((value) => ({ ...value, confidenceMax: event.target.value }))} />
        </label>
        <label className="checkbox-filter">
          <input type="checkbox" checked={filters.bookmarked} onChange={(event) => setFilters((value) => ({ ...value, bookmarked: event.target.checked }))} />
          Bookmarked only
        </label>
        <button type="button" className="secondary-button" onClick={resetFilters}>Reset filters</button>
      </div>

      {updated && <p className="analytics-updated">Last updated: {updated.toLocaleString()}</p>}
      {error && <div className="analytics-error" role="alert">{error}</div>}
      {loading && <div className="analytics-skeleton" aria-label="Loading analytics">Loading analytics…</div>}

      {!loading && data && (
        <>
          {totals?.total === 0 ? (
            <div className="analytics-empty">
              <Database size={34} />
              <h2>No verification data available yet.</h2>
              <p>Verify news to start generating analytics.</p>
              <Link className="primary-button" to="/verify">Verify News</Link>
            </div>
          ) : (
            <>
              <div className="analytics-overview">
                <Card icon={ShieldCheck} title="Saved verifications" value={totals?.total ?? 0} detail="Saved history only" />
                <Card icon={ShieldAlert} title="Potentially fake" value={(live.classifications || []).find((item) => item._id === 'potentially_fake')?.count ?? 0} detail="Model prediction" />
                <Card icon={ShieldCheck} title="Potentially real" value={(live.classifications || []).find((item) => item._id === 'potentially_real')?.count ?? 0} detail="Model prediction" />
                <Card icon={BrainCircuit} title="Average confidence" value={percent(totals?.average_confidence)} detail="Maximum class probability" />
                <Card icon={Clock3} title="Average processing" value={formatMs(totals?.average_processing_time_ms)} detail="End-to-end recorded time" />
                <Card icon={Bookmark} title="Bookmarks" value={totals?.bookmarked ?? 0} detail="Saved bookmarks" />
              </div>

              <div className="analytics-grid analytics-grid-two">
                <article className="analytics-panel">
                  <h2>Verification trends</h2>
                  {trendData.length ? (
                    <div className="chart-container" role="img" aria-label="Verification activity trend chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={trendData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="date" />
                          <YAxis allowDecimals={false} />
                          <Tooltip />
                          <Legend />
                          <Line type="monotone" dataKey="total" name="Total" stroke="#6366f1" />
                          <Line type="monotone" dataKey="fake" name="Potentially fake" stroke="#ef4444" />
                          <Line type="monotone" dataKey="real" name="Potentially real" stroke="#22c55e" />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty />}
                </article>
                <article className="analytics-panel">
                  <h2>Classification distribution</h2>
                  {classificationData.length ? (
                    <div className="chart-container" role="img" aria-label="Classification distribution chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie data={classificationData} dataKey="value" nameKey="name" innerRadius="55%" outerRadius="82%" paddingAngle={2}>
                            {classificationData.map((item, index) => <Cell key={item.name} fill={index === 0 ? '#ef4444' : '#22c55e'} />)}
                          </Pie>
                          <Tooltip />
                          <Legend />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty />}
                </article>
              </div>

              <div className="analytics-grid analytics-grid-two">
                <article className="analytics-panel">
                  <h2>Model usage</h2>
                  {modelData.length ? (
                    <div className="chart-container">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={modelData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="name" />
                          <YAxis allowDecimals={false} />
                          <Tooltip />
                          <Bar dataKey="count" name="Verifications" fill="#6366f1" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty />}
                </article>
                <article className="analytics-panel">
                  <h2>Confidence distribution</h2>
                  {confidenceData.length ? (
                    <div className="chart-container">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={confidenceData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="name" />
                          <YAxis allowDecimals={false} />
                          <Tooltip />
                          <Bar dataKey="count" name="Predictions" fill="#06b6d4" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty />}
                </article>
              </div>

              <div className="analytics-grid analytics-grid-two">
                <article className="analytics-panel">
                  <h2>Model performance</h2>
                  {performanceData.length ? (
                    <div className="chart-container compact-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={performanceData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="name" />
                          <YAxis domain={[0, 100]} tickFormatter={(value) => `${value}%`} />
                          <Tooltip formatter={(value) => `${Number(value).toFixed(2)}%`} />
                          <Legend />
                          <Bar dataKey="accuracy" name="Accuracy" fill="#6366f1" />
                          <Bar dataKey="macroF1" name="Macro F1" fill="#22c55e" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <ChartEmpty />}
                  <div className="analytics-table-wrap">
                    <table className="analytics-table">
                      <thead><tr><th>Model</th><th>Split</th><th>Accuracy</th><th>Macro F1</th><th>ROC-AUC</th></tr></thead>
                      <tbody>
                        {(data.model_performance?.models || []).map((model) => {
                          const test = model.metrics.held_out_test
                          const validation = model.metrics.validation
                          const metric = test || validation
                          return (
                            <tr key={model.id}>
                              <td>{model.display_name}</td>
                              <td>{test ? 'Held-out test' : 'Validation'}</td>
                              <td>{typeof metric?.accuracy === 'number' ? percent(metric.accuracy) : 'N/A'}</td>
                              <td>{typeof (metric?.f1_macro || metric?.['macro_f1']) === 'number' ? percent(metric.f1_macro || metric.macro_f1) : 'N/A'}</td>
                              <td>{typeof metric?.roc_auc === 'number' ? percent(metric.roc_auc) : 'N/A'}</td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                </article>
                <article className="analytics-panel">
                  <h2>System status</h2>
                  <div className="status-grid">
                    {Object.entries(data.system_status || {}).filter(([key]) => key !== 'checked_at').map(([key, value]) => (
                      <div className="status-row" key={key}>
                        <Activity size={16} />
                        <span>{key.replaceAll('_', ' ')}</span>
                        <strong className={value === 'available' ? 'status-ok' : 'status-warning'}>{value}</strong>
                      </div>
                    ))}
                  </div>
                  {data.system_status?.checked_at && <small>Checked: {new Date(data.system_status.checked_at).toLocaleString()}</small>}
                </article>
              </div>

              <h2 className="analytics-section-title">Saved evaluation confusion matrices</h2>
              <div className="analytics-grid analytics-grid-two">
                {(data.model_performance?.models || []).map((model) => (
                  <ConfusionMatrix key={model.id} model={model} />
                ))}
              </div>

              <div className="analytics-grid analytics-grid-two">
                <article className="analytics-panel">
                  <h2>Processing time</h2>
                  <div className="metric-list">
                    <div><span>Average</span><strong>{formatMs(totals?.average_processing_time_ms)}</strong></div>
                    <div><span>Median</span><strong>{formatMs(totals?.median_processing_time_ms)}</strong></div>
                    <div><span>Fastest</span><strong>{formatMs(totals?.minimum_processing_time_ms)}</strong></div>
                    <div><span>Slowest</span><strong>{formatMs(totals?.maximum_processing_time_ms)}</strong></div>
                    <div><span>95th percentile</span><strong>{formatMs(totals?.p95_processing_time_ms)}</strong></div>
                  </div>
                </article>
                <article className="analytics-panel">
                  <h2>Explainable AI</h2>
                  <div className="metric-list">
                    <div><span>Generated explanations</span><strong>{totals?.explanation_count ?? 0}</strong></div>
                    <div><span>Failures</span><strong>{totals?.explanation_failure_count ?? 0}</strong></div>
                    <div><span>Truncated inputs</span><strong>{totals?.truncated_explanation_count ?? 0}</strong></div>
                    <div><span>Average generation time</span><strong>{formatMs(totals?.average_explanation_time_ms)}</strong></div>
                  </div>
                  {(live.explanation_methods || []).length ? (
                    <div className="analytics-table-wrap">
                      <table className="analytics-table">
                        <thead><tr><th>Method</th><th>Count</th></tr></thead>
                        <tbody>{live.explanation_methods.map((item, index) => <tr key={`${item._id}-${index}`}><td>{item._id || 'Unknown'}</td><td>{item.count}</td></tr>)}</tbody>
                      </table>
                    </div>
                  ) : <ChartEmpty text="No stored explanation methods." />}
                </article>
              </div>

              <article className="analytics-panel">
                <h2>Recent saved verification activity</h2>
                <div className="analytics-table-wrap">
                  <table className="analytics-table">
                    <thead><tr><th>Time</th><th>Headline</th><th>Prediction</th><th>Confidence</th><th>Model</th><th>Processing</th><th></th></tr></thead>
                    <tbody>
                      {(live.recent || []).map((record) => (
                        <tr key={record.verification_id}>
                          <td>{record.created_at ? new Date(record.created_at).toLocaleString() : 'N/A'}</td>
                          <td>{record.headline ? record.headline.slice(0, 80) : 'Headline unavailable'}</td>
                          <td>{record.prediction?.classification || 'unknown'}</td>
                          <td>{percent(record.prediction?.confidence)}</td>
                          <td>{modelNames[record.prediction?.actual_model] || record.prediction?.actual_model || 'Unknown'}</td>
                          <td>{formatMs(record.processing_time_ms)}</td>
                          <td><Link to={`/history/${record.verification_id}`}>View</Link></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!live.recent?.length && <ChartEmpty text="No recent verification records." />}
              </article>

              <div className="analytics-grid analytics-grid-two">
                <article className="analytics-panel">
                  <h2>News sources</h2>
                  {(live.sources || []).length ? (
                    <div className="analytics-table-wrap">
                      <table className="analytics-table">
                        <thead><tr><th>Source</th><th>References</th></tr></thead>
                        <tbody>{live.sources.slice(0, 10).map((source, index) => <tr key={`${source._id}-${index}`}><td>{source._id || 'Unknown'}</td><td>{source.references}</td></tr>)}</tbody>
                      </table>
                    </div>
                  ) : <ChartEmpty text="No stored News API article references." />}
                </article>
                <article className="analytics-panel">
                  <h2>User feedback</h2>
                  {(live.feedback || []).length ? (
                    <div className="status-grid">
                      {live.feedback.map((item) => (
                        <div className="status-row" key={item._id || 'unknown'}><ThumbsUp size={16} /><span>{item._id || 'Unknown'}</span><strong>{item.count}</strong></div>
                      ))}
                    </div>
                  ) : <ChartEmpty text="No feedback submissions." />}
                </article>
              </div>
            </>
          )}
        </>
      )}
    </section>
  )
}

export default AnalyticsPage
