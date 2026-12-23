import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BrainCircuit,
  Database,
  Newspaper,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { api } from '../services/api'

function HomePage() {
  const [status, setStatus] = useState(null)
  const [models, setModels] = useState([])
  const [historyCount, setHistoryCount] = useState(null)

  useEffect(() => {
    let active = true
    Promise.all([
      api.health(),
      api.models(),
      api.history({ page: 1, page_size: 1 }),
    ])
      .then(([health, modelResponse, history]) => {
        if (!active) return
        setStatus(health)
        setModels(modelResponse.models || [])
        setHistoryCount(history.total_records)
      })
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [])

  const features = [
    ['AI-Powered News Detection', 'Use available ML and DistilBERT models.', BrainCircuit],
    ['Real-Time News Retrieval', 'Review current News API coverage.', Newspaper],
    ['Explainable AI', 'Inspect actual feature and token contributions.', Sparkles],
    ['Verification History', 'Search and manage MongoDB records.', Database],
  ]

  return (
    <div className="home-page">
      <section className="hero-section">
        <div>
          <span className="eyebrow">AI-powered news intelligence</span>
          <h1>Verify Before You Believe.</h1>
          <p>
            Analyze news with machine learning, deep learning, real-time evidence
            and explainable model behavior.
          </p>
          <div className="hero-actions">
            <Link className="primary-button" to="/verify">Verify News Now</Link>
            <Link className="secondary-button" to="/models">Explore AI Models</Link>
          </div>
        </div>
        <div className="hero-visual" aria-hidden="true">
          <ShieldCheck />
          <span className="orbit orbit-one" />
          <span className="orbit orbit-two" />
        </div>
      </section>

      <section className="status-strip" aria-label="System status">
        <div>
          <strong>{models.filter((item) => item.available).length}</strong>
          <span>Available AI models</span>
        </div>
        <div>
          <strong>{historyCount ?? '—'}</strong>
          <span>Saved verifications</span>
        </div>
        <div>
          <strong>{status?.database?.available ? 'Online' : 'Unavailable'}</strong>
          <span>Database status</span>
        </div>
        <div>
          <strong>{status?.model_availability?.default_model || '—'}</strong>
          <span>Default model</span>
        </div>
      </section>

      <section className="section-block">
        <span className="eyebrow">Core capabilities</span>
        <h2>One platform, multiple perspectives</h2>
        <div className="feature-grid">
          {features.map(([title, description, Icon]) => (
            <article className="feature-card" key={title}>
              <Icon />
              <h3>{title}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="workflow-section">
        <span className="eyebrow">How FACTORA works</span>
        <h2>From claim to informed review</h2>
        <ol className="workflow-grid">
          <li><span>01</span><strong>Submit</strong><p>Enter a headline or article.</p></li>
          <li><span>02</span><strong>Analyze</strong><p>Generate an AI prediction.</p></li>
          <li><span>03</span><strong>Retrieve</strong><p>Review available news coverage.</p></li>
          <li><span>04</span><strong>Understand</strong><p>Inspect evidence and explanations.</p></li>
        </ol>
      </section>

      <section className="home-disclaimer">
        <ShieldCheck />
        <div>
          <h2>Evidence, not certainty</h2>
          <p>
            FACTORA assists investigation. AI confidence and article relevance
            are not proof that a claim is true or false.
          </p>
        </div>
      </section>
    </div>
  )
}

export default HomePage
