import { API_BASE_URL } from './apiBaseUrl'

let csrfToken = ''

export function setCsrfToken(token) {
  csrfToken = token || ''
}

export function getCsrfToken() {
  return csrfToken
}

export async function authRequest(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
      ...(options.headers || {}),
    },
  })
  let payload = {}
  try {
    payload = await response.json()
  } catch {
    payload = {}
  }
  if (!response.ok) {
    const message = payload?.error?.message || 'Authentication request failed.'
    const error = new Error(message)
    error.status = response.status
    error.code = payload?.error?.code
    throw error
  }
  return payload
}

export async function loadCsrf() {
  const payload = await authRequest('/api/auth/csrf')
  setCsrfToken(payload.csrf_token)
  return payload.csrf_token
}
