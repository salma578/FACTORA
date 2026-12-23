import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { authRequest, loadCsrf, setCsrfToken } from '../services/authService'

export const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [authError, setAuthError] = useState('')

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      await loadCsrf()
      const payload = await authRequest('/api/auth/me')
      setUser(payload.user)
      setAuthError('')
    } catch (error) {
      setUser(null)
      setCsrfToken('')
      setAuthError(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const login = useCallback(async (email, password, rememberMe) => {
    await loadCsrf()
    const payload = await authRequest('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password, remember_me: rememberMe }),
    })
    setCsrfToken(payload.csrf_token)
    setUser(payload.user)
    setAuthError('')
    return payload.user
  }, [])

  const logout = useCallback(async () => {
    await authRequest('/api/auth/logout', { method: 'POST' })
    setUser(null)
    setCsrfToken('')
    setAuthError('')
  }, [])

  const value = useMemo(
    () => ({ user, loading, authError, refresh, login, logout, setUser }),
    [user, loading, authError, refresh, login, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
