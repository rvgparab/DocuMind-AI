import { apiRequest } from './apiClient'

export const authService = {
  async register({ fullName, email, password }) {
    const response = await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        full_name: fullName,
        email,
        password,
      }),
    })
    return response.data
  },

  async login({ email, password }) {
    const response = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        email,
        password,
      }),
    })
    return response.data
  },

  async logout() {
    await apiRequest('/auth/logout', {
      method: 'POST',
    })
  },

  async getCurrentUser() {
    const response = await apiRequest('/auth/me', {
      method: 'GET',
    })
    return response.data
  },
}
