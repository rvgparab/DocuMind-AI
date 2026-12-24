import {
  ApiError,
  apiRequest,
  getCookie,
  notifyUnauthorized,
  parseRetryAfterSeconds,
  resolveApiBaseUrl,
} from './apiClient'

const CSRF_COOKIE_NAME = 'documind_csrf'
const CSRF_HEADER_NAME = 'X-CSRF-Token'

export const documentService = {
  uploadDocument(file, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      const baseUrl = resolveApiBaseUrl()
      xhr.open('POST', `${baseUrl}/documents/upload`, true)
      xhr.withCredentials = true

      const csrfToken = getCookie(CSRF_COOKIE_NAME)
      if (csrfToken) {
        xhr.setRequestHeader(CSRF_HEADER_NAME, csrfToken)
      }

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && typeof onProgress === 'function') {
          const percent = Math.round((event.loaded / event.total) * 100)
          onProgress(percent)
        }
      }

      xhr.onload = () => {
        let payload = null
        try {
          payload = xhr.responseText ? JSON.parse(xhr.responseText) : null
        } catch {
          payload = null
        }

        if (xhr.status >= 200 && xhr.status < 300 && payload?.success !== false) {
          resolve(payload?.data ?? null)
          return
        }

        if (xhr.status === 401) {
          notifyUnauthorized('/documents/upload')
        }

        const retryAfterSeconds =
          xhr.status === 429
            ? parseRetryAfterSeconds(xhr.getResponseHeader('Retry-After'), payload)
            : null
        const message =
          xhr.status === 429 && retryAfterSeconds
            ? `Too many uploads. Please wait ${retryAfterSeconds} second(s) before trying again.`
            : payload?.message || `Upload failed with status ${xhr.status}`

        reject(
          new ApiError(
            message,
            {
              status: xhr.status,
              errorCode: payload?.error_code || `HTTP_${xhr.status}`,
              details: payload?.details ?? null,
              retryAfterSeconds,
            },
          ),
        )
      }

      xhr.onerror = () => {
        reject(
          new ApiError(
            'Network error while uploading PDF. Please check that the backend is running.',
            { status: 0, errorCode: 'NETWORK_ERROR' },
          ),
        )
      }

      const formData = new FormData()
      formData.append('file', file)
      xhr.send(formData)
    })
  },

  async listDocuments({ page = 1, pageSize = 20, status = '', search = '', signal } = {}) {
    const params = new URLSearchParams()
    params.set('page', String(page))
    params.set('page_size', String(pageSize))
    if (status) {
      params.set('status', status)
    }
    if (search.trim()) {
      params.set('search', search.trim())
    }
    const response = await apiRequest(`/documents?${params.toString()}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async getDocument(documentId) {
    const response = await apiRequest(`/documents/${documentId}`, {
      method: 'GET',
    })
    return response.data
  },

  async getDocumentStatus(documentId) {
    const response = await apiRequest(`/documents/${documentId}/status`, {
      method: 'GET',
    })
    return response.data
  },

  async getDocumentPages(documentId) {
    const response = await apiRequest(`/documents/${documentId}/pages`, {
      method: 'GET',
    })
    return response.data
  },

  async deleteDocument(documentId) {
    await apiRequest(`/documents/${documentId}`, {
      method: 'DELETE',
    })
  },

  getDocumentFileUrl(documentId, { download = false } = {}) {
    const baseUrl = resolveApiBaseUrl()
    const suffix = download ? '?download=true' : ''
    return `${baseUrl}/documents/${documentId}/file${suffix}`
  },
}
