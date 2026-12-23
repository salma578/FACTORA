import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, LoaderCircle } from 'lucide-react'
import { authRequest, loadCsrf } from '../services/authService'

function strength(password) {
  let score = 0
  if (password.length >= 10) score++
  if (/[a-z]/.test(password)) score++
  if (/[A-Z]/.test(password)) score++
  if (/[0-9]/.test(password)) score++
  if (/[^A-Za-z0-9]/.test(password)) score++
  return score
}

function RegisterPage() {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const score = strength(password)

  async function submit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setSuccess('')
    try {
      await loadCsrf()
      await authRequest('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          confirm_password: confirmPassword,
          accept_terms: acceptTerms,
        }),
      })
      setSuccess('Account created. Redirecting to sign in...')
      window.setTimeout(() => navigate('/login'), 700)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-card panel">
        <p className="eyebrow">Create account</p>
        <h1>Join FACTORA</h1>
        {error && <p className="error-banner" role="alert">{error}</p>}
        {success && <p className="success-banner" role="status">{success}</p>}
        <form onSubmit={submit}>
          <label htmlFor="register-name">Full name</label>
          <input id="register-name" value={fullName} onChange={(event) => setFullName(event.target.value)} autoComplete="name" required />
          <label htmlFor="register-email">Email address</label>
          <input id="register-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" required />
          <label htmlFor="register-password">Password</label>
          <div className="password-field">
            <input id="register-password" type={visible ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" required />
            <button type="button" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible((value) => !value)}>
              {visible ? <EyeOff size={18} /> : <Eye size={18} />}
            </button>
          </div>
          <div className="password-strength" aria-label={`Password strength ${score} of 5`}>
            {[1, 2, 3, 4, 5].map((part) => <span key={part} className={score >= part ? 'active' : ''} />)}
          </div>
          <label htmlFor="register-confirm">Confirm password</label>
          <input id="register-confirm" type={visible ? 'text' : 'password'} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} autoComplete="new-password" required />
          <label className="auth-checkbox">
            <input type="checkbox" checked={acceptTerms} onChange={(event) => setAcceptTerms(event.target.checked)} />
            I agree to the terms and privacy notice
          </label>
          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? <LoaderCircle className="spin" size={16} /> : null}
            {loading ? 'Creating account...' : 'Create account'}
          </button>
          <p className="auth-links"><Link to="/login">Already have an account? Sign in</Link></p>
        </form>
      </section>
    </div>
  )
}

export default RegisterPage
