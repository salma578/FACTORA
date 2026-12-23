import { useState } from 'react'
import { Link } from 'react-router-dom'
import { authRequest, loadCsrf } from '../services/authService'

function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      await loadCsrf()
      const payload = await authRequest('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email }),
      })
      setMessage(payload.message)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-card panel">
        <p className="eyebrow">Account recovery</p>
        <h1>Forgot password</h1>
        {error && <p className="error-banner" role="alert">{error}</p>}
        {message && <p className="success-banner" role="status">{message}</p>}
        <form onSubmit={submit}>
          <label htmlFor="forgot-email">Registered email</label>
          <input id="forgot-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
          <button className="primary-button" type="submit">Request reset</button>
          <p className="auth-links"><Link to="/login">Back to sign in</Link></p>
        </form>
      </section>
    </div>
  )
}

export default ForgotPasswordPage
