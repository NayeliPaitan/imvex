import { createContext, useContext, useState, useCallback, useEffect } from 'react'
import api from '../api'

const AuthContext = createContext(null)

// El token se guarda una sola vez ('token'); el usuario vive en memoria y se obtiene de /api/auth/me.
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(() => !!localStorage.getItem('token'))

  // Al cargar la aplicación con un token guardado, el servidor lo verifica.
  useEffect(() => {
    if (!localStorage.getItem('token')) { setLoading(false); return }
    let cancelled = false
    api.get('/api/auth/me')
      .then(res => { if (!cancelled) setUser(res.data) })
      .catch(err => {
        if (cancelled) return
        // Token inválido o vencido: se limpia la sesión (el interceptor de api.js redirige a /login).
        if (err.response?.status === 401) localStorage.removeItem('token')
        setUser(null)
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [])

  const login = useCallback(async (username, password) => {
    const res = await api.post('/api/auth/login', { username, password })
    const { access_token, ...profile } = res.data
    localStorage.setItem('token', access_token)
    localStorage.removeItem('user') // limpieza de versiones anteriores, que guardaban el token dentro del usuario
    setUser(profile)
    return profile
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    setUser(null)
  }, [])

  const updateUser = useCallback((patch) => {
    setUser(prev => (prev ? { ...prev, ...patch } : prev))
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
