import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from './App'
import AnalyticsPage from './pages/AnalyticsPage'
import DownloadReportButton from './components/reports/DownloadReportButton'
import LoginPage from './pages/LoginPage'
import { AuthProvider } from './context/AuthContext'
import { getHistory, setBookmark } from './services/historyApi'

vi.mock('./services/authService', () => ({
  authRequest: vi.fn().mockImplementation(async (path) => {
    if (path === '/api/auth/csrf') return { csrf_token: 'test-token' }
    if (path === '/api/auth/me') return { user: null }
    if (path === '/api/auth/login') return {
      csrf_token: 'test-token',
      user: { id: 'test-user', full_name: 'Test User', role: 'user', email: 'test@example.com' },
    }
    return {}
  }),
  loadCsrf: vi.fn().mockResolvedValue('test-token'),
  setCsrfToken: vi.fn(),
  getCsrfToken: vi.fn().mockReturnValue('test-token'),
}))

vi.mock('./services/api', () => ({
  api: {
    health: vi.fn().mockResolvedValue({
      database: { available: true },
      model_availability: { default_model: 'distilbert' },
    }),
    models: vi.fn().mockResolvedValue({ models: [] }),
    history: vi.fn().mockResolvedValue({ total_records: 0 }),
  },
}))

vi.mock('./services/analyticsService', () => ({
  getAnalytics: vi.fn().mockResolvedValue({
    live: {
      totals: {
        total: 1,
        average_confidence: 0.87,
        average_processing_time_ms: 250,
        median_processing_time_ms: 250,
        minimum_processing_time_ms: 100,
        maximum_processing_time_ms: 400,
        p95_processing_time_ms: 390,
        explanation_count: 1,
        explanation_failure_count: 0,
        truncated_explanation_count: 0,
        average_explanation_time_ms: 50,
        bookmarked: 0,
      },
      classifications: [{ _id: 'potentially_real', count: 1 }],
      trends: [{ _id: '2026-12-16', total: 1, fake: 0, real: 1 }],
      models: [{ _id: 'distilbert', count: 1, avg_confidence: 0.87, avg_processing: 250 }],
      confidence_buckets: [{ _id: 0.8, count: 1 }],
      sources: [],
      explanation_methods: [{ _id: 'token_occlusion', count: 1 }],
      feedback: [],
      recent: [],
    },
    model_performance: {
      models: [{
        id: 'distilbert',
        display_name: 'DistilBERT',
        metrics: {
          held_out_test: {
            accuracy: 0.9982,
            f1_macro: 0.9981,
            roc_auc: 0.9999,
            confusion_matrix: [[1790, 0], [7, 2110]],
          },
        },
      }],
    },
    system_status: {
      flask_backend: 'available',
      mongodb: 'available',
      checked_at: '2026-12-16T09:00:00Z',
    },
  }),
  analyticsExportUrl: vi.fn().mockReturnValue('/api/analytics/export'),
}))

test('renders the FACTORA home page', async () => {
  window.history.pushState({}, '', '/')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Verify Before You Believe.' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Verify News Now' })).toBeInTheDocument()
})

test('renders the custom 404 page', async () => {
  window.history.pushState({}, '', '/unknown-page')
  render(<App />)
  expect(await screen.findByRole('heading', { name: '404' })).toBeInTheDocument()
})

test('renders the analytics dashboard', async () => {
  render(
    <MemoryRouter initialEntries={['/analytics']}>
      <AnalyticsPage />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('heading', { name: 'Analytics Dashboard' })).toBeInTheDocument()
  expect(screen.getAllByText('Saved verifications').length).toBeGreaterThan(0)
  expect(screen.getAllByText('DistilBERT').length).toBeGreaterThan(0)
})

test('renders report options and supports closing', async () => {
  render(
    <MemoryRouter>
      <DownloadReportButton
        snapshotId="test-snapshot"
        label="Download PDF Report"
      />
    </MemoryRouter>,
  )
  screen.getByRole('button', { name: 'Download PDF Report' }).click()
  expect(await screen.findByRole('dialog', { name: 'Configure report' })).toBeInTheDocument()
  expect(screen.getByText('Submitted article/excerpt')).toBeInTheDocument()
  screen.getByRole('button', { name: 'Close report options' }).click()
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

test('renders login form and accepts input', async () => {
  render(
    <MemoryRouter
      initialEntries={[{
        pathname: '/login',
        state: { message: 'Password changed successfully. Please sign in again.' },
      }]}
    >
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    </MemoryRouter>,
  )
  const email = await screen.findByLabelText('Email address')
  fireEvent.change(email, { target: { value: 'test@example.com' } })
  expect(email).toHaveValue('test@example.com')
  expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent(
    'Password changed successfully. Please sign in again.',
  )
})

test('history requests include session cookies and CSRF tokens', async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ records: [] }),
  })
  vi.stubGlobal('fetch', fetchMock)

  try {
    await getHistory()
    await setBookmark('verification-1', true)

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining('/api/history'),
      expect.objectContaining({
        credentials: 'include',
        headers: expect.objectContaining({ 'X-CSRF-Token': 'test-token' }),
      }),
    )
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining('/api/history/verification-1/bookmark'),
      expect.objectContaining({
        credentials: 'include',
        headers: expect.objectContaining({ 'X-CSRF-Token': 'test-token' }),
      }),
    )
  } finally {
    vi.unstubAllGlobals()
  }
})
