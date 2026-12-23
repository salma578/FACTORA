import { useEffect, useState } from 'react'
import { useTheme } from '../context/theme'
import { api } from '../services/api'

function SettingsPage() {
  const { mode, setMode } = useTheme()
  const [preferences, setPreferences] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('factora-preferences')) || {}
    } catch {
      return {}
    }
  })
  const [status, setStatus] = useState(null)

  useEffect(() => {
    api.health().then(setStatus).catch(() => undefined)
  }, [])

  function update(key, value) {
    setPreferences((current) => {
      const next = { ...current, [key]: value }
      localStorage.setItem('factora-preferences', JSON.stringify(next))
      return next
    })
  }

  function reset() {
    localStorage.removeItem('factora-preferences')
    setPreferences({})
    setMode('system')
  }

  return (
    <div className="settings-page">
      <header className="page-heading">
        <span className="eyebrow">Local preferences</span>
        <h1>Settings</h1>
      </header>
      <section className="settings-panel">
        <label>
          Theme
          <select value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="system">System</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </label>
        <label>
          Default model
          <select
            value={preferences.defaultModel || 'auto'}
            onChange={(event) => update('defaultModel', event.target.value)}
          >
            <option value="auto">Automatic</option>
            <option value="logistic_regression">Logistic Regression</option>
            <option value="multinomial_naive_bayes">Naive Bayes</option>
            <option value="linear_svm_calibrated">Calibrated Linear SVM</option>
            <option value="distilbert">DistilBERT</option>
          </select>
        </label>
        <label>
          Explanation preference
          <select
            value={preferences.explanation || 'auto'}
            onChange={(event) => update('explanation', event.target.value)}
          >
            <option value="auto">Automatic</option>
            <option value="direct">Direct</option>
            <option value="lime">LIME</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={preferences.saveHistory !== false}
            onChange={(event) => update('saveHistory', event.target.checked)}
          />
          Save verification history
        </label>
        <button type="button" onClick={reset}>Reset preferences</button>
      </section>
      <section className="settings-status">
        <h2>Backend status</h2>
        <p>{status ? 'Backend connected' : 'Checking backend...'}</p>
        {status && (
          <>
            <p>Database: {status.database?.available ? 'available' : 'unavailable'}</p>
            <p>Default model: {status.model_availability?.default_model}</p>
          </>
        )}
      </section>
    </div>
  )
}

export default SettingsPage
