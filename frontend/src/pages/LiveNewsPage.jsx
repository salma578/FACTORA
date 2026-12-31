import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { api } from '../services/api'

function LiveNewsPage() {
  const [category, setCategory] = useState('general')
  const [country, setCountry] = useState('us')
  const [articles, setArticles] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [retrievedAt, setRetrievedAt] = useState('')
  const [providerAttribution, setProviderAttribution] = useState(null)
  const [query, setQuery] = useState('')

  async function loadLatest() {
    setLoading(true)
    setError('')
    try {
      const response = await api.latestNews({
        category,
        country,
        max_results: 20,
      })
      setArticles(response.articles || [])
      setRetrievedAt(response.retrieval_timestamp || '')
      setProviderAttribution(response.provider_attribution || null)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }

  }

  async function search(event) {
    event.preventDefault()
    if (!query.trim()) {
      setError('Enter a search query.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const response = await api.newsSearch({
        query,
        language: 'en',
        max_results: 20,
      })
      setArticles(response.articles || [])
      setRetrievedAt(response.retrieval_timestamp || '')
      setProviderAttribution(response.provider_attribution || null)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    api.latestNews({
      category,
      country,
      max_results: 20,
    })
      .then((response) => {
        if (active) {
          setArticles(response.articles || [])
          setRetrievedAt(response.retrieval_timestamp || '')
          setProviderAttribution(response.provider_attribution || null)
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
  }, [category, country])

  return (
    <div className="live-news-page">
      <header className="page-heading">
        <span className="eyebrow">Available news coverage</span>
        <h1>Live News</h1>
        <p>Browse recent article metadata. Coverage and article details vary by provider.</p>
      </header>
      <div className="news-controls">
        <form onSubmit={search}>
          <input
            aria-label="Search live news"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search available news"
          />
          <button type="submit" disabled={loading}>Search</button>
        </form>
        <label>
          Category
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="general">General</option>
            <option value="business">Business</option>
            <option value="entertainment">Entertainment</option>
            <option value="health">Health</option>
            <option value="science">Science</option>
            <option value="sports">Sports</option>
            <option value="technology">Technology</option>
          </select>
        </label>
        <label>
          Country
          <input
            value={country}
            maxLength="2"
            onChange={(event) => setCountry(event.target.value.toLowerCase())}
          />
        </label>
        <button type="button" onClick={loadLatest} disabled={loading}>
          <RefreshCw className={loading ? 'spin' : ''} />
          Refresh
        </button>
      </div>
      {retrievedAt && <small>Retrieved: {retrievedAt}</small>}
      {providerAttribution && (
        <>
          <p className="news-attribution">
            News metadata provided by{' '}
            <a
              href={providerAttribution.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {providerAttribution.name}
            </a>
            .
          </p>
          <small>
            GDELT topics are keyword searches, and displayed dates are GDELT
            seendate metadata.
          </small>
        </>
      )}
      {error && <p className="error-banner">{error}</p>}
      {loading && <p>Loading available headlines...</p>}
      {!loading && !articles.length && <p>No live headlines were returned.</p>}
      <div className="news-card-grid">
        {articles.map((item) => (
          <article className="news-card live-card" key={item.url}>
            {item.image_url && (
              <img src={item.image_url} alt="" loading="lazy" />
            )}
            <h2>{item.title}</h2>
            <p>{item.description || 'No description available.'}</p>
            <small>
              {item.source_name} · {item.published_at}
              {item.date_source ? ` · ${item.date_source}` : ''}
            </small>
            <div className="card-actions">
              {item.url && (
                <a href={item.url} target="_blank" rel="noopener noreferrer">
                  Read original
                </a>
              )}
              <Link
                to="/verify"
                state={{
                  headline: item.title || '',
                  article: item.description || '',
                }}
              >
                Verify This News
              </Link>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}

export default LiveNewsPage
