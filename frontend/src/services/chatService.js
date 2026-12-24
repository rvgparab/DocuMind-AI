import { apiRequest } from './apiClient'

export const chatService = {
  async listConversations({ page = 1, pageSize = 50, signal } = {}) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    const response = await apiRequest(`/conversations?${params.toString()}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async createConversation({ title, documentIds = [] }) {
    const response = await apiRequest('/conversations', {
      method: 'POST',
      body: JSON.stringify({
        title,
        document_ids: documentIds,
      }),
    })
    return response.data
  },

  async getConversation(conversationId, { signal } = {}) {
    const response = await apiRequest(`/conversations/${conversationId}`, {
      method: 'GET',
      signal,
    })
    return response.data
  },

  async updateConversation(conversationId, { title, documentIds } = {}) {
    const payload = {}
    if (title !== undefined) {
      payload.title = title
    }
    if (documentIds !== undefined) {
      payload.document_ids = documentIds
    }
    const response = await apiRequest(`/conversations/${conversationId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
    return response.data
  },

  async deleteConversation(conversationId) {
    await apiRequest(`/conversations/${conversationId}`, {
      method: 'DELETE',
    })
  },

  async attachDocuments(conversationId, documentIds) {
    const response = await apiRequest(`/conversations/${conversationId}/documents`, {
      method: 'POST',
      body: JSON.stringify({
        document_ids: documentIds,
      }),
    })
    return response.data
  },

  async detachDocument(conversationId, documentId) {
    const response = await apiRequest(
      `/conversations/${conversationId}/documents/${documentId}`,
      {
        method: 'DELETE',
      },
    )
    return response.data
  },

  async listMessages(conversationId, { page = 1, pageSize = 50, signal } = {}) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    })
    const response = await apiRequest(
      `/conversations/${conversationId}/messages?${params.toString()}`,
      {
        method: 'GET',
        signal,
      },
    )
    return response.data
  },

  async askQuestion(conversationId, question) {
    const response = await apiRequest(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ question }),
    })
    return response.data
  },

  async getMessageDetail(messageId) {
    const response = await apiRequest(`/messages/${messageId}`, {
      method: 'GET',
    })
    return response.data
  },

  async getMessageCitations(messageId) {
    const response = await apiRequest(`/messages/${messageId}/citations`, {
      method: 'GET',
    })
    return response.data
  },

  async getCitationDetail(citationId) {
    const response = await apiRequest(`/citations/${citationId}`, {
      method: 'GET',
    })
    return response.data
  },
}
