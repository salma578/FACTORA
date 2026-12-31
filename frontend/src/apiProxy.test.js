import { afterEach, expect, test, vi } from 'vitest'
import handler from '../api/[...path].js'

function createResponse() {
  return {
    headers: {},
    status: vi.fn(function setStatus(status) {
      this.statusCode = status
      return this
    }),
    json: vi.fn(function sendJson(payload) {
      this.payload = payload
      return this
    }),
    setHeader: vi.fn(function setHeader(name, value) {
      this.headers[name] = value
    }),
    end: vi.fn(function end(body) {
      this.body = body
    }),
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

test('proxies API cookies, JSON requests, and PDF response headers', async () => {
  vi.stubEnv('BACKEND_API_URL', 'https://factora-api.example')
  const fetchMock = vi.fn().mockResolvedValue({
    status: 200,
    headers: {
      get: (name) =>
        ({
          'content-type': 'application/pdf',
          'content-disposition': 'attachment; filename="report.pdf"',
        })[name] || null,
      getSetCookie: () => ['session=opaque; HttpOnly; Secure; SameSite=Lax'],
    },
    arrayBuffer: async () => new TextEncoder().encode('pdf').buffer,
  })
  vi.stubGlobal('fetch', fetchMock)
  const req = {
    method: 'POST',
    url: '/api/reports/generate?format=pdf',
    headers: {
      accept: 'application/pdf',
      'content-type': 'application/json',
      cookie: 'session=opaque',
      'x-csrf-token': 'csrf-value',
    },
    body: { snapshot_id: 'snapshot-1' },
  }
  const res = createResponse()

  await handler(req, res)

  expect(fetchMock).toHaveBeenCalledOnce()
  const [url, options] = fetchMock.mock.calls[0]
  expect(url.toString()).toBe(
    'https://factora-api.example/api/reports/generate?format=pdf',
  )
  expect(options.method).toBe('POST')
  expect(options.headers.get('cookie')).toBe('session=opaque')
  expect(options.headers.get('x-csrf-token')).toBe('csrf-value')
  expect(JSON.parse(options.body.toString())).toEqual({
    snapshot_id: 'snapshot-1',
  })
  expect(res.headers['set-cookie']).toEqual([
    'session=opaque; HttpOnly; Secure; SameSite=Lax',
  ])
  expect(res.headers['content-disposition']).toContain('report.pdf')
  expect(res.body.toString()).toBe('pdf')
})

test('rejects non-HTTPS backend URLs without contacting them', async () => {
  vi.stubEnv('BACKEND_API_URL', 'http://localhost:5000')
  const fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  const res = createResponse()

  await handler({ method: 'GET', url: '/api/health', headers: {} }, res)

  expect(fetchMock).not.toHaveBeenCalled()
  expect(res.status).toHaveBeenCalledWith(503)
  expect(res.payload.error).toContain('temporarily unavailable')
})

test('rejects oversized streamed request bodies', async () => {
  vi.stubEnv('BACKEND_API_URL', 'https://factora-api.example')
  const fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  async function* requestChunks() {
    yield Buffer.alloc(1_048_577)
  }
  const req = {
    method: 'POST',
    url: '/api/predict',
    headers: {},
    [Symbol.asyncIterator]: requestChunks,
  }
  const res = createResponse()

  await handler(req, res)

  expect(fetchMock).not.toHaveBeenCalled()
  expect(res.status).toHaveBeenCalledWith(413)
  expect(res.payload.error).toContain('too large')
})
