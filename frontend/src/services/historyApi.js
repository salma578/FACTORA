import { getCsrfToken } from './authService'
import { API_BASE_URL } from './apiBaseUrl'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
      ...(getCsrfToken()
        ? { 'X-CSRF-Token': getCsrfToken() }
        : {}),
    },
  })
  const payload = await response.json()
  if (!response.ok) {
    throw new Error(payload?.error?.message || 'History request failed.')
  }
  return payload
}

export function getHistory(params = {}) {
  const query = new URLSearchParams(
    Object.fromEntries(
      Object.entries(params).filter(([, value]) => value !== ''),
    ),
  ).toString()
  return request(`/api/history${query ? `?${query}` : ''}`)
}

export function getHistoryDetails(verificationId) {
  return request(`/api/history/${encodeURIComponent(verificationId)}`)
}

export function setBookmark(verificationId, isBookmarked) {
  return request(`/api/history/${encodeURIComponent(verificationId)}/bookmark`, {
    method: 'PATCH',
    body: JSON.stringify({ is_bookmarked: isBookmarked }),
  })
}

export function deleteHistoryRecord(verificationId) {
  return request(`/api/history/${encodeURIComponent(verificationId)}`, {
    method: 'DELETE',
  })
}

export function submitFeedback(verificationId, category, comment) {
  return request('/api/feedback', {
    method: 'POST',
    body: JSON.stringify({
      verification_id: verificationId,
      category,
      comment,
    }),
  })
}

export function getDatabaseStatus() {
  return request('/api/database/status')
}
