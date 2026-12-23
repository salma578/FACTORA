import { useEffect, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../services/api'

const descriptions = {
  logistic_regression: 'TF-IDF linear supervised classification.',
  multinomial_naive_bayes: 'Probabilistic classification using TF-IDF features.',
  linear_svm_calibrated: 'Linear SVM decision score with calibrated probabilities.',
  distilbert: 'Transformer contextual text classification with 256 WordPieces.',
}

function ModelComparisonPage() {
  const [comparison, setComparison] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.modelComparison()
      .then(setComparison)
      .catch((requestError) => setError(requestError.message))
  }, [])

  const chartData = (comparison?.models || [])
    .filter((item) => item.metrics?.held_out_test)
    .map((item) => ({
      name: item.display_name,
      accuracy: item.metrics.held_out_test.accuracy,
      macroF1: item.metrics.held_out_test.f1_macro,
    }))

  return (
    <div className="models-page">
      <header className="page-heading">
        <span className="eyebrow">Measured model reports</span>
        <h1>AI Model Comparison</h1>
        <p>Actual validation and held-out test metrics from existing reports.</p>
      </header>
      {error && <p className="error-banner">{error}</p>}
      {comparison && (
        <p className="recommendation">
          Validation-based default: <strong>{comparison.default_model}</strong>
        </p>
      )}
      <div className="model-card-grid">
        {(comparison?.models || []).map((item) => (
          <article className="model-card" key={item.id}>
            <h2>{item.display_name}</h2>
            <p>{descriptions[item.id]}</p>
            <span className={item.available ? 'status-ok' : 'status-warning'}>
              {item.available ? 'Available' : 'Unavailable'}
            </span>
            {item.metrics?.held_out_test && (
              <dl>
                <dt>Test accuracy</dt>
                <dd>{item.metrics.held_out_test.accuracy?.toFixed(4)}</dd>
                <dt>Test macro F1</dt>
                <dd>{item.metrics.held_out_test.f1_macro?.toFixed(4)}</dd>
              </dl>
            )}
          </article>
        ))}
      </div>
      {chartData.length > 0 && (
        <section className="chart-panel">
          <h2>Held-out test comparison</h2>
          <ResponsiveContainer width="100%" height={340}>
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="name" />
              <YAxis domain={[0, 1]} />
              <Tooltip />
              <Bar dataKey="accuracy" fill="#6366f1" name="Accuracy" />
              <Bar dataKey="macroF1" fill="#06b6d4" name="Macro F1" />
            </BarChart>
          </ResponsiveContainer>
          <p>Metrics are actual held-out test values, not accuracy claims.</p>
        </section>
      )}
    </div>
  )
}

export default ModelComparisonPage
