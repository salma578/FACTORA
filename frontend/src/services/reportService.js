import { getCsrfToken } from './authService'
import { API_BASE_URL } from './apiBaseUrl'

export async function downloadReportPdf(path, body) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: body ? 'POST' : 'GET',
    credentials: 'include',
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(getCsrfToken() ? { 'X-CSRF-Token': getCsrfToken() } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) {
    let message = 'The PDF report could not be generated.'
    try {
      const payload = await response.json()
      message = payload?.error?.message || message
    } catch {
      // Keep the user-facing fallback message.
    }
    throw new Error(message)
  }
  const contentType = response.headers.get('content-type') || ''
  if (!contentType.includes('application/pdf')) {
    throw new Error('The server returned an invalid PDF response.')
  }
  const blob = await response.blob()
  if (!blob.size) {
    throw new Error('The generated PDF was empty.')
  }
  const url = URL.createObjectURL(blob)
  return { blob, url }
}

