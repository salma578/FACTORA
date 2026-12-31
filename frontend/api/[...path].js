const MAX_REQUEST_BYTES = 1_048_576
const REQUEST_HEADERS = ['accept', 'content-type', 'cookie', 'x-csrf-token']
const RESPONSE_HEADERS = [
  'cache-control',
  'content-disposition',
  'content-type',
  'expires',
  'last-modified',
  'pragma',
  'vary',
]

class RequestTooLargeError extends Error {}

function getBackendOrigin() {
  const configured = process.env.BACKEND_API_URL
  if (!configured) {
    throw new Error('BACKEND_API_URL is not configured.')
  }
  const backend = new URL(configured)
  if (
    backend.protocol !== 'https:' ||
    !backend.hostname ||
    backend.username ||
    backend.password ||
    backend.pathname !== '/' ||
    backend.search ||
    backend.hash
  ) {
    throw new Error('BACKEND_API_URL must be an HTTPS origin.')
  }
  return backend.origin
}

async function getRequestBody(req) {
  const body = req.body
  if (body === null) return Buffer.from('null')
  if (
    body === undefined &&
    (req.method === 'GET' || req.method === 'HEAD')
  ) {
    return undefined
  }
  if (Buffer.isBuffer(body)) return body
  if (typeof body === 'string') return Buffer.from(body)
  if (typeof body === 'object') return Buffer.from(JSON.stringify(body))
  if (req.method === 'GET' || req.method === 'HEAD') return undefined

  const chunks = []
  let length = 0
  for await (const chunk of req) {
    const bytes = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk)
    length += bytes.length
    if (length > MAX_REQUEST_BYTES) {
      throw new RequestTooLargeError()
    }
    chunks.push(bytes)
  }
  return length ? Buffer.concat(chunks, length) : undefined
}

export default async function handler(req, res) {
  try {
    const backendOrigin = getBackendOrigin()
    const requestPath = req.url || ''
    if (!requestPath.startsWith('/api/')) {
      res.status(404).json({ error: 'Not found.' })
      return
    }

    const body = await getRequestBody(req)
    if (body && body.length > MAX_REQUEST_BYTES) {
      res.status(413).json({ error: 'Request body is too large.' })
      return
    }

    const headers = new Headers()
    for (const name of REQUEST_HEADERS) {
      const value = req.headers[name]
      if (typeof value === 'string') headers.set(name, value)
    }
    const upstream = await fetch(new URL(requestPath, backendOrigin), {
      method: req.method,
      headers,
      body,
      redirect: 'manual',
    })
    res.statusCode = upstream.status
    for (const name of RESPONSE_HEADERS) {
      const value = upstream.headers.get(name)
      if (value) res.setHeader(name, value)
    }
    const cookies = upstream.headers.getSetCookie?.()
    if (cookies?.length) res.setHeader('set-cookie', cookies)
    res.end(Buffer.from(await upstream.arrayBuffer()))
  } catch (error) {
    if (error instanceof RequestTooLargeError) {
      res.status(413).json({ error: 'Request body is too large.' })
      return
    }
    console.error(
      'FACTORA API proxy request failed:',
      error instanceof Error ? error.name : 'UnknownError',
    )
    res.status(503).json({ error: 'The FACTORA API is temporarily unavailable.' })
  }
}
