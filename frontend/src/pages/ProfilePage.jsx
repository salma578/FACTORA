import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { authRequest, setCsrfToken } from '../services/authService'
import { api } from '../services/api'

function ProfilePage() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [stats, setStats] = useState(null)

  useEffect(() => {
    api.historyStatistics().then(setStats).catch((requestError) => {
      setError(requestError.message)
    })
  }, [])

  async function saveProfile(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const payload = await authRequest('/api/auth/profile', {
        method: 'PUT',
        body: JSON.stringify({ full_name: fullName }),
      })
      setUser(payload.user)
      setMessage('Profile updated.')
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function changePassword(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      await authRequest('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      })
      setCsrfToken('')
      navigate('/login', {
        replace: true,
        state: { message: 'Password changed successfully. Please sign in again.' },
      })
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <section className="profile-page">
      <header className="page-heading"><span className="eyebrow">Account</span><h1>Profile</h1></header>
      {error && <p className="error-banner" role="alert">{error}</p>}
      {message && <p className="success-banner" role="status">{message}</p>}
      <div className="profile-grid">
        <article className="panel">
          <div className="profile-avatar">{user?.full_name?.slice(0, 1)?.toUpperCase()}</div>
          <p>{user?.email}</p>
          <p>Role: {user?.role}</p>
          <p>Account created: {user?.created_at ? new Date(user.created_at).toLocaleDateString() : 'Unavailable'}</p>
          <p>Last login: {user?.last_login ? new Date(user.last_login).toLocaleString() : 'Not available yet'}</p>
          <p>Total analyses: {stats?.total_verifications ?? '—'}</p>
          <p>Total bookmarks: {stats?.bookmarked_records ?? '—'}</p>
          <form onSubmit={saveProfile}>
            <label htmlFor="profile-name">Full name</label>
            <input id="profile-name" value={fullName} onChange={(event) => setFullName(event.target.value)} />
            <button className="primary-button" type="submit">Save profile</button>
          </form>
        </article>
        <article className="panel">
          <h2>Change password</h2>
          <form onSubmit={changePassword}>
            <label htmlFor="current-password">Current password</label>
            <input id="current-password" type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} />
            <label htmlFor="new-password">New password</label>
            <input id="new-password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
            <label htmlFor="confirm-new-password">Confirm password</label>
            <input id="confirm-new-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
            <button className="primary-button" type="submit">Change password</button>
          </form>
        </article>
      </div>
    </section>
  )
}

export default ProfilePage
