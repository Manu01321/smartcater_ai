import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { tokenStorage } from '../api/client'
import { authApi } from '../api/services'

const AuthContext = createContext(null)

export function getRoleHomeRoute(role) {
  switch (role) {
    case 'CATERER':
      return '/caterer'
    case 'CLIENT':
      return '/client'
    case 'HEAD_CHEF':
      return '/chef'
    case 'SUPPLIER':
      return '/supplier'
    default:
      return '/login'
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem('sc_user')
    return raw ? JSON.parse(raw) : null
  })
  const [loading, setLoading] = useState(() => Boolean(tokenStorage.getAccess()))

  const syncUser = useCallback(async () => {
    if (!tokenStorage.getAccess()) {
      setLoading(false)
      return
    }
    try {
      const { data } = await authApi.me()
      setUser(data)
      localStorage.setItem('sc_user', JSON.stringify(data))
    } catch {
      tokenStorage.clear()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    syncUser()
  }, [syncUser])

  const login = async (email, password) => {
    const { data } = await authApi.login({ email, password })
    tokenStorage.setTokens(data.access, data.refresh)
    localStorage.setItem('sc_user', JSON.stringify(data.user))
    setUser(data.user)
    return data.user
  }

  const register = async (payload) => {
    const { data } = await authApi.register(payload)
    tokenStorage.setTokens(data.access, data.refresh)
    localStorage.setItem('sc_user', JSON.stringify(data.user))
    setUser(data.user)
    return data.user
  }

  const logout = async () => {
    const refresh = tokenStorage.getRefresh()
    try {
      if (refresh) await authApi.logout(refresh)
    } catch {
      // Clear local session regardless of server response
    } finally {
      tokenStorage.clear()
      setUser(null)
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, isAuthenticated: Boolean(user), login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
