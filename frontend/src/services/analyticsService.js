import { apiRequest } from './api'
import { API_BASE_URL } from './apiBaseUrl'

export function analyticsQuery(filters) {
  const params = new URLSearchParams()
  if (filters.range && filters.range !== 'all') params.set('range', filters.range)
  if (filters.range === 'custom') {
    if (filters.from) params.set('from', filters.from)
    if (filters.to) params.set('to', filters.to)
  }
  if (filters.model) params.set('model', filters.model)
  if (filters.classification) params.set('classification', filters.classification)
  if (filters.bookmarked) params.set('bookmarked', 'true')
  if (filters.confidenceMin !== undefined) params.set('confidence_min', filters.confidenceMin)
  if (filters.confidenceMax !== undefined) params.set('confidence_max', filters.confidenceMax)
  if (filters.interval) params.set('interval', filters.interval)
  const query = params.toString()
  return `/api/analytics/dashboard${query ? `?${query}` : ''}`
}

export function getAnalytics(filters, signal) {
  return apiRequest(analyticsQuery(filters), { signal, timeoutMs: 60000 })
}

export function analyticsExportUrl(filters) {
  const base = analyticsQuery(filters).replace('/dashboard', '/export')
  return `${API_BASE_URL}${base}`
}
