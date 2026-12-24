const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
const CSRF_COOKIE_NAME = 'documind_csrf'
const CSRF_HEADER_NAME = 'X-CSRF-Token'
const AUTH_LIFECYCLE_PATHS = new Set([
  '/auth/login',
  '/auth/register',
  '/auth/logout',
  '/auth/me',
])

const unauthorizedListeners = new Set()

export function subscribeUnauthorized(listener) {
  unauthorizedListeners.add(listener)
  return () => {
    unauthorizedListeners.delete(listener)
  }
}

export function notifyUnauthorized(path = '') {
  const normalized = path.startsWith('/') ? path : `/${path}`
  if (AUTH_LIFECYCLE_PATHS.has(normalized)) {
    return
  }
  for (const listener of unauthorizedListeners) {
    listener({ path: normalized })
  }
}

export function resolveApiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL
  if (configured && configured.trim()) {
    return configured.trim().replace(/\/+$/, '')
  }
  const hostname = typeof window !== 'undefined' ? window.location.hostname : 'localhost'
  return `http://${hostname}:8000/api/v1`
}

export function getCookie(name) {
  if (typeof document === 'undefined' || !document.cookie) {
    return null
  }
  const cookies = document.cookie.split(';')
  for (const rawCookie of cookies) {
    const cookie = rawCookie.trim()
    if (cookie.startsWith(`${name}=`)) {
      return decodeURIComponent(cookie.slice(name.length + 1))
    }
  }
  return null
}

export function parseRetryAfterSeconds(headerValue, payload) {
  const fromDetails = Number(payload?.details?.retry_after_seconds)
  if (Number.isFinite(fromDetails) && fromDetails > 0) {
    return Math.ceil(fromDetails)
  }
  if (headerValue) {
    const parsed = Number(headerValue)
    if (Number.isFinite(parsed) && parsed > 0) {
      return Math.ceil(parsed)
    }
  }
  return null
}

export class ApiError extends Error {
  constructor(
    message,
    {
      status = 500,
      errorCode = 'API_ERROR',
      details = null,
      retryAfterSeconds = null,
    } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errorCode = errorCode
    this.details = details
    this.retryAfterSeconds = retryAfterSeconds
  }
}

function extractErrorMessage(payload, fallback, status, retryAfterSeconds) {
  if (status === 429 || payload?.error_code === 'RATE_LIMIT_EXCEEDED') {
    if (retryAfterSeconds) {
      return `Too many requests. Please wait ${retryAfterSeconds} second(s) before trying again.`
    }
    return payload?.message || 'Too many requests. Please wait a moment before trying again.'
  }

  if (!payload) {
    return fallback
  }
  if (Array.isArray(payload.details) && payload.details.length > 0) {
    const firstDetail = payload.details[0]
    if (firstDetail?.msg) {
      return firstDetail.msg.replace(/^Value error,\s*/i, '')
    }
  }
  return payload.message || fallback
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const headers = new Headers(options.headers || {})

  if (options.body !== undefined && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  // Attach double-submit CSRF header on state-changing requests when a CSRF cookie exists.
  if (UNSAFE_METHODS.has(method)) {
    const csrfToken = getCookie(CSRF_COOKIE_NAME)
    if (csrfToken && !headers.has(CSRF_HEADER_NAME)) {
      headers.set(CSRF_HEADER_NAME, csrfToken)
    }
  }

  const baseUrl = resolveApiBaseUrl()
  const normalizedPath = path.startsWith('/') ? path : `/${path}`

  let response
  try {
    response = await fetch(`${baseUrl}${normalizedPath}`, {
      ...options,
      method,
      headers,
      credentials: 'include',
    })
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw err
    }
    throw new ApiError(
      'Unable to reach the DocuMind AI server. Please check that the backend is running.',
      { status: 0, errorCode: 'NETWORK_ERROR' },
    )
  }

  let payload = null
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    payload = await response.json().catch(() => null)
  }

  if (!response.ok || payload?.success === false) {
    const retryAfterSeconds =
      response.status === 429
        ? parseRetryAfterSeconds(response.headers.get('retry-after'), payload)
        : null
    if (response.status === 401) {
      notifyUnauthorized(normalizedPath)
    }
    const message = extractErrorMessage(
      payload,
      `Request failed with status ${response.status}`,
      response.status,
      retryAfterSeconds,
    )
    throw new ApiError(message, {
      status: response.status,
      errorCode: payload?.error_code || `HTTP_${response.status}`,
      details: payload?.details ?? null,
      retryAfterSeconds,
    })
  }

  return payload
}
