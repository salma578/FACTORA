import { getCsrfToken } from './authService'
import { API_BASE_URL } from './apiBaseUrl'

export async function apiRequest(
  path,
  { method = 'GET', body, signal, timeoutMs = 30000 } = {},
) {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs)
  const externalSignal = signal
  if (externalSignal) {
    externalSignal.addEventListener('abort', () => controller.abort(), {
      once: true,
    })
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      credentials: 'include',
      headers: {
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(getCsrfToken() ? { 'X-CSRF-Token': getCsrfToken() } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
    let payload
    try {
      payload = await response.json()
    } catch {
      payload = {}
    }
    if (!response.ok) {
      const message =
        payload?.error?.message ||
        `Request failed with status ${response.status}.`
      const error = new Error(message)
      error.code = payload?.error?.code || 'request_failed'
      error.status = response.status
      throw error
    }
    return payload
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('The request timed out. Please try again.')
    }
    throw error
  } finally {
    window.clearTimeout(timeout)
  }
}

export const api = {
  health: () => apiRequest('/api/health'),
  models: () => apiRequest('/api/models'),
  modelComparison: () => apiRequest('/api/model-comparison'),
  verify: (body, signal) =>
    apiRequest('/api/verify', { method: 'POST', body, signal }),
  predict: (body) =>
    apiRequest('/api/predict', { method: 'POST', body }),
  explain: (body) =>
    apiRequest('/api/explain', { method: 'POST', body }),
  explainCompare: (body) =>
    apiRequest('/api/explain/compare', { method: 'POST', body }),
  analyzeText: (body) =>
    apiRequest('/api/analyze/text', { method: 'POST', body }),
  newsStatus: () => apiRequest('/api/news/status'),
  latestNews: (params = {}) => {
    const query = new URLSearchParams(params).toString()
    return apiRequest(`/api/news/latest${query ? `?${query}` : ''}`)
  },
  newsSearch: (body) =>
    apiRequest('/api/news/search', { method: 'POST', body }),
  databaseStatus: () => apiRequest('/api/database/status'),
  history: (params = {}) => {
    const query = new URLSearchParams(params).toString()
    return apiRequest(`/api/history${query ? `?${query}` : ''}`)
  },
  historyDetails: (id) =>
    apiRequest(`/api/history/${encodeURIComponent(id)}`),
  bookmark: (id, isBookmarked) =>
    apiRequest(`/api/history/${encodeURIComponent(id)}/bookmark`, {
      method: 'PATCH',
      body: { is_bookmarked: isBookmarked },
    }),
  deleteHistory: (id) =>
    apiRequest(`/api/history/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  feedback: (body) =>
    apiRequest('/api/feedback', { method: 'POST', body }),
  historyStatistics: () => apiRequest('/api/history/statistics'),
}
