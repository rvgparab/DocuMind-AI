import {
  ApiError,
  apiRequest,
  notifyUnauthorized,
  parseRetryAfterSeconds,
  resolveApiBaseUrl,
} from './apiClient'

function parseDownloadFilename(contentDisposition, reportId) {
  if (contentDisposition) {
    const quotedMatch = contentDisposition.match(/filename="([^"]+)"/i)
    if (quotedMatch?.[1]) {
      return quotedMatch[1]
    }
    const plainMatch = contentDisposition.match(/filename=([^;\s]+)/i)
    if (plainMatch?.[1]) {
      return plainMatch[1].replace(/^["']|["']$/g, '')
    }
  }
  return `documind-report-${reportId}.pdf`
}

export const reportService = {
  async createReport({ title, researchQuestion, documentIds = [], collectionId = null }) {
    const payload = {
      title,
      research_question: researchQuestion,
      document_ids: documentIds,
    }
    if (collectionId) {
      payload.collection_id = collectionId
    }
    const response = await apiRequest('/reports', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    return response.data
  },

  async listReports({ page = 1, pageSize = 20, status = '', search = '', signal } = {}) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    if (status) {
      params.set('status', status)
    }
    if (search.trim()) {
      params.set('search', search.trim())
    }
    const response = await apiRequest(`/reports?${params.toString()}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async getReportDetail(reportId, { signal } = {}) {
    const response = await apiRequest(`/reports/${reportId}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async renameReport(reportId, title) {
    const response = await apiRequest(`/reports/${reportId}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    })
    return response.data
  },

  async deleteReport(reportId) {
    await apiRequest(`/reports/${reportId}`, {
      method: 'DELETE',
    })
  },

  async exportReportPdf(reportId) {
    const baseUrl = resolveApiBaseUrl()
    const path = `/reports/${reportId}/export?format=pdf`

    let response
    try {
      response = await fetch(`${baseUrl}${path}`, {
        method: 'GET',
        credentials: 'include',
      })
    } catch {
      throw new ApiError(
        'Unable to reach the DocuMind AI server to export this PDF.',
        { status: 0, errorCode: 'NETWORK_ERROR' },
      )
    }

    if (!response.ok) {
      let payload = null
      const contentType = response.headers.get('content-type') || ''
      if (contentType.includes('application/json')) {
        payload = await response.json().catch(() => null)
      }
      if (response.status === 401) {
        notifyUnauthorized(path)
      }
      const retryAfterSeconds =
        response.status === 429
          ? parseRetryAfterSeconds(response.headers.get('retry-after'), payload)
          : null
      throw new ApiError(
        payload?.message || `PDF export failed with status ${response.status}`,
        {
          status: response.status,
          errorCode: payload?.error_code || `HTTP_${response.status}`,
          details: payload?.details ?? null,
          retryAfterSeconds,
        },
      )
    }

    const blob = await response.blob()
    const filename = parseDownloadFilename(
      response.headers.get('content-disposition'),
      reportId,
    )
    return { blob, filename }
  },
}
