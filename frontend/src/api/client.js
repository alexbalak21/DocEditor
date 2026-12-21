/**
 * fetch wrapper for /api/v1.
 *  - cookies carry the JWTs (HttpOnly); we only echo the readable de_csrf cookie in X-CSRF-Token
 *  - "token_expired" (short-lived access JWT) -> one shared silent refresh, then the request is retried
 *  - any other 401 -> the session is over: auth store is cleared and the router sends you to /login
 */
export class ApiError extends Error {
  constructor(message, status, code, body) { super(message); this.status = status; this.code = code; this.body = body }
}

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }

const csrf = () => document.cookie.split('; ').find((c) => c.startsWith('de_csrf='))?.slice(8) || ''
let refreshing = null

async function raw(method, path, body, opts = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (method !== 'GET') headers['X-CSRF-Token'] = csrf()
  const res = await fetch('/api/v1' + path, {
    method, headers, credentials: 'same-origin', cache: 'no-store',
    body: body !== undefined ? JSON.stringify(body) : undefined, signal: opts.signal,
  })
  return res
}

async function parse(res) {
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) return res.json().catch(() => ({}))
  return res.text()
}

export async function refreshSession() {
  refreshing ||= raw('POST', '/auth/refresh').then((r) => r.ok).finally(() => { refreshing = null })
  return refreshing
}

export async function request(method, path, body, opts = {}) {
  let res = await raw(method, path, body, opts)
  let data = await parse(res)
  if (res.status === 401 && data?.code === 'token_expired' && !opts.noRefresh) {
    if (await refreshSession()) { res = await raw(method, path, body, opts); data = await parse(res) }
  }
  if (!res.ok) {
    const err = new ApiError(data?.error || res.statusText || 'Request failed', res.status, data?.code || 'error', data)
    if (res.status === 401 && !opts.public && ['unauthorized', 'token_expired'].includes(err.code)) onUnauthorized()
    throw err
  }
  return data
}

export const api = {
  get: (p, o) => request('GET', p, undefined, o),
  post: (p, b = {}, o) => request('POST', p, b, o),
  put: (p, b = {}, o) => request('PUT', p, b, o),
  del: (p, o) => request('DELETE', p, undefined, o),
  delBody: (p, b, o) => request('DELETE', p, b, o),
}

export function download(filename, obj) {
  const blob = new Blob([typeof obj === 'string' ? obj : JSON.stringify(obj, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = filename; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}
