import { useState } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { authRequest, loadCsrf } from '../services/authService'

function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      await loadCsrf()
      await authRequest('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({
          token: params.get('token') || '',
          new_password: password,
          confirm_password: confirmPassword,
        }),
      })
      setMessage('Password reset successfully.')
      window.setTimeout(() => navigate('/login'), 700)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-card panel">
        <p className="eyebrow">Account recovery</p>
        <h1>Reset password</h1>
        {error && <p className="error-banner" role="alert">{error}</p>}
        {message && <p className="success-banner" role="status">{message}</p>}
        <form onSubmit={submit}>
          <label htmlFor="reset-password">New password</label>
          <input id="reset-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required />
          <label htmlFor="reset-confirm">Confirm password</label>
          <input id="reset-confirm" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required />
          <button className="primary-button" type="submit">Reset password</button>
        </form>
      </section>
    </div>
  )
}

export default ResetPasswordPage
