import { apiRequest } from './apiClient'

export const collectionService = {
  async listCollections({ page = 1, pageSize = 20, search = '', signal } = {}) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    if (search.trim()) {
      params.set('search', search.trim())
    }
    const response = await apiRequest(`/collections?${params.toString()}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async createCollection({ name, description = null, documentIds = [] }) {
    const response = await apiRequest('/collections', {
      method: 'POST',
      body: JSON.stringify({
        name,
        description: description?.trim() ? description.trim() : null,
        document_ids: documentIds,
      }),
    })
    return response.data
  },

  async getCollection(collectionId, { search = '', signal } = {}) {
    const params = new URLSearchParams()
    if (search.trim()) {
      params.set('search', search.trim())
    }
    const query = params.toString()
    const response = await apiRequest(
      `/collections/${collectionId}${query ? `?${query}` : ''}`,
      {
        method: 'GET',
        signal,
      },
    )
    return response.data
  },

  async updateCollection(collectionId, { name, description } = {}) {
    const payload = {}
    if (name !== undefined) {
      payload.name = name
    }
    if (description !== undefined) {
      payload.description = description?.trim() ? description.trim() : null
    }
    const response = await apiRequest(`/collections/${collectionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
    return response.data
  },

  async deleteCollection(collectionId) {
    await apiRequest(`/collections/${collectionId}`, {
      method: 'DELETE',
    })
  },

  async addDocument(collectionId, documentId) {
    const response = await apiRequest(`/collections/${collectionId}/documents`, {
      method: 'POST',
      body: JSON.stringify({
        document_id: documentId,
      }),
    })
    return response.data
  },

  async removeDocument(collectionId, documentId) {
    const response = await apiRequest(
      `/collections/${collectionId}/documents/${documentId}`,
      {
        method: 'DELETE',
      },
    )
    return response.data
  },
}
