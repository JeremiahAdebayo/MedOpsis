import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import * as authService from '../services/auth.js'

const AuthContext = createContext(null)
const TOKEN_KEY = 'medopsis_access_token'

function clearStoredSession() {
  window.sessionStorage.removeItem(TOKEN_KEY)
}

function storeSession(token) {
  window.sessionStorage.setItem(TOKEN_KEY, token)
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(null)
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sessionError, setSessionError] = useState(null)

  const refreshCurrentUser = useCallback(async () => {
    const storedToken = window.sessionStorage.getItem(TOKEN_KEY)
    if (!storedToken) {
      setToken(null)
      setUser(null)
      setSessionError(null)
      setLoading(false)
      return
    }

    setLoading(true)
    setSessionError(null)
    try {
      const currentUser = await authService.getCurrentUser(storedToken)
      setToken(storedToken)
      setUser(currentUser)
    } catch (error) {
      if (error.status === 401) {
        clearStoredSession()
        setToken(null)
        setUser(null)
      } else {
        setSessionError(error.message)
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshCurrentUser()
  }, [refreshCurrentUser])

  const establishSession = useCallback(async (credentials) => {
    const result = await authService.login(credentials)
    try {
      const currentUser = await authService.getCurrentUser(result.access_token)
      storeSession(result.access_token)
      setToken(result.access_token)
      setUser(currentUser)
      setSessionError(null)
      return currentUser
    } catch (error) {
      clearStoredSession()
      setToken(null)
      setUser(null)
      throw error
    }
  }, [])

  const login = useCallback(
    async (credentials) => {
      setSessionError(null)
      return establishSession(credentials)
    },
    [establishSession],
  )

  const signup = useCallback(
    async (userDetails) => {
      await authService.signup(userDetails)
      try {
        return await establishSession({
          email: userDetails.email,
          password: userDetails.password,
        })
      } catch (error) {
        throw new authService.AuthApiError(
          `Your account was created, but automatic sign-in failed. Please sign in. ${error.message}`,
          { status: error.status, fieldErrors: error.fieldErrors },
        )
      }
    },
    [establishSession],
  )

  const logout = useCallback(async () => {
    const activeToken = token || window.sessionStorage.getItem(TOKEN_KEY)
    clearStoredSession()
    setToken(null)
    setUser(null)
    setSessionError(null)

    if (!activeToken) return null
    try {
      await authService.logout(activeToken)
      return null
    } catch (error) {
      return error.message
    }
  }, [token])

  const expireSession = useCallback(() => {
    clearStoredSession()
    setToken(null)
    setUser(null)
    setSessionError(null)
  }, [])

  const value = useMemo(
    () => ({
      token,
      user,
      loading,
      sessionError,
      login,
      signup,
      logout,
      expireSession,
      refreshCurrentUser,
    }),
    [
      token,
      user,
      loading,
      sessionError,
      login,
      signup,
      logout,
      expireSession,
      refreshCurrentUser,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
