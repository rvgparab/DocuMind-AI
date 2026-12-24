import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { subscribeUnauthorized } from '../services/apiClient'
import { authService } from '../services/authService'
import { AuthContext } from './authContextValue'

const SESSION_EXPIRED_NOTICE =
  'Your session expired or was signed out. Please sign in again to continue.'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [isInitializing, setIsInitializing] = useState(true)
  const [sessionExpiredMessage, setSessionExpiredMessage] = useState('')
  const userRef = useRef(null)

  useEffect(() => {
    userRef.current = user
  }, [user])

  const refreshUser = useCallback(async () => {
    try {
      const currentUser = await authService.getCurrentUser()
      setUser(currentUser)
      setSessionExpiredMessage('')
      return currentUser
    } catch {
      setUser(null)
      return null
    }
  }, [])

  useEffect(() => {
    let active = true
    async function hydrateSession() {
      try {
        const currentUser = await authService.getCurrentUser()
        if (active) {
          setUser(currentUser)
        }
      } catch {
        if (active) {
          setUser(null)
        }
      } finally {
        if (active) {
          setIsInitializing(false)
        }
      }
    }

    hydrateSession()
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    return subscribeUnauthorized(() => {
      // Only raise one expiration notice when transitioning out of an active session.
      if (!userRef.current) {
        return
      }
      userRef.current = null
      setUser(null)
      setSessionExpiredMessage(SESSION_EXPIRED_NOTICE)
    })
  }, [])

  const clearSessionNotice = useCallback(() => {
    setSessionExpiredMessage('')
  }, [])

  const register = useCallback(async (credentials) => {
    return authService.register(credentials)
  }, [])

  const login = useCallback(async (credentials) => {
    const loggedInUser = await authService.login(credentials)
    userRef.current = loggedInUser
    setUser(loggedInUser)
    setSessionExpiredMessage('')
    return loggedInUser
  }, [])

  const logout = useCallback(async () => {
    try {
      await authService.logout()
    } finally {
      userRef.current = null
      setUser(null)
      setSessionExpiredMessage('')
    }
  }, [])

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isInitializing,
      sessionExpiredMessage,
      clearSessionNotice,
      register,
      login,
      logout,
      refreshUser,
    }),
    [
      user,
      isInitializing,
      sessionExpiredMessage,
      clearSessionNotice,
      register,
      login,
      logout,
      refreshUser,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
