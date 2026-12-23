import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, LoaderCircle } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { setCsrfToken } from '../services/authService'

function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const location = useLocation()
  const notice = typeof location.state?.message === 'string'
    ? location.state.message
    : ''
  const { login, setUser } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (notice) {
      setUser(null)
      setCsrfToken('')
    }
  }, [notice, setUser])

  return (
    <div className="auth-page">
      <section className="auth-card panel">
        <p className="eyebrow">FACTORA account</p>
        <h1>Welcome back</h1>
        <p>Sign in to access your private verification workspace.</p>
        {notice && <p className="success-banner" role="status">{notice}</p>}
        {error && <p className="error-banner" role="alert">{error}</p>}
        <form onSubmit={async (event) => {
          event.preventDefault()
          setLoading(true)
          setError('')
          try {
            await login(email, password, rememberMe)
            navigate('/dashboard', { replace: true })
          } catch (requestError) {
            setError(requestError.message)
          } finally {
            setLoading(false)
          }
        }}>
          <label htmlFor="login-email">Email address</label>
          <input id="login-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" required />
          <label htmlFor="login-password">Password</label>
          <div className="password-field">
            <input id="login-password" type={visible ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
            <button type="button" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible((value) => !value)}>
              {visible ? <EyeOff size={18} /> : <Eye size={18} />}
            </button>
          </div>
          <label className="auth-checkbox">
            <input type="checkbox" checked={rememberMe} onChange={(event) => setRememberMe(event.target.checked)} />
            Remember me
          </label>
          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? <LoaderCircle className="spin" size={16} /> : null}
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
          <div className="auth-links">
            <Link to="/forgot-password">Forgot password?</Link>
            <Link to="/register">Create an account</Link>
          </div>
        </form>
      </section>
    </div>
  )
}

export default LoginPage
