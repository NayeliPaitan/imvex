import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Mail, AlertCircle, CheckCircle2, ArrowLeft } from 'lucide-react'
import AuthCard from '../components/AuthCard'
import api from '../api'

export default function ForgotPassword() {
  const [identifier, setIdentifier] = useState('')
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const r = await api.post('/api/auth/forgot-password', { identifier: identifier.trim() })
      setMessage(r.data.message)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'No se pudo enviar la solicitud. Intenta de nuevo.')
    } finally { setLoading(false) }
  }

  return (
    <AuthCard title="Recuperar contraseña" subtitle="Te enviaremos un enlace para crear una nueva contraseña">
      {message ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{
            display: 'flex', gap: 10, alignItems: 'flex-start', padding: '12px', background: 'var(--success-dim)',
            border: '1px solid var(--success)', borderRadius: 'var(--radius-sm)', color: 'var(--success)', fontSize: 13,
          }}>
            <CheckCircle2 size={16} style={{ flexShrink: 0, marginTop: 1 }} /> {message}
          </div>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
            El enlace vence a los 60 minutos y solo se puede usar una vez. Revisa también la carpeta de spam.
          </p>
          <Link to="/login" className="btn btn-ghost" style={{ justifyContent: 'center' }}>
            <ArrowLeft size={14} /> Volver al inicio de sesión
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="form-group">
            <label htmlFor="identifier" className="form-label">Usuario o correo</label>
            <input id="identifier" className="form-input" type="text" autoFocus required maxLength={150}
              placeholder="usuario o correo@empresa.com" value={identifier}
              onChange={e => setIdentifier(e.target.value)} />
          </div>
          {error && (
            <div style={{
              display: 'flex', alignItems: 'center', gap: 8, padding: '10px 12px', background: 'var(--danger-dim)',
              border: '1px solid var(--danger)', borderRadius: 'var(--radius-sm)', color: 'var(--danger)', fontSize: 13,
            }}>
              <AlertCircle size={15} /> {error}
            </div>
          )}
          <button type="submit" className="btn btn-primary" disabled={loading || !identifier.trim()}
            style={{ width: '100%', justifyContent: 'center', padding: 10 }}>
            <Mail size={15} /> {loading ? 'Enviando…' : 'Enviar enlace'}
          </button>
          <Link to="/login" style={{ textAlign: 'center', fontSize: 13, color: 'var(--accent)', textDecoration: 'none' }}>
            Volver al inicio de sesión
          </Link>
        </form>
      )}
    </AuthCard>
  )
}
