import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { KeyRound, AlertCircle, Eye, EyeOff } from 'lucide-react'
import AuthCard from '../components/AuthCard'
import api from '../api'

export default function ResetPassword() {
  const [params] = useSearchParams()
  // El token se lee una sola vez, se guarda en estado y se quita de la barra de direcciones
  const [token] = useState(() => params.get('token') || '')
  const navigate = useNavigate()
  const [form, setForm] = useState({ password: '', confirm: '' })
  const [show, setShow] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [invalid, setInvalid] = useState(!token)

  useEffect(() => {
    if (window.location.search) window.history.replaceState(window.history.state, '', window.location.pathname)
  }, [])

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (form.password.length < 8 || form.password.length > 72) {
      setError('La contraseña debe tener entre 8 y 72 caracteres'); return
    }
    if (form.password !== form.confirm) { setError('Las contraseñas no coinciden'); return }
    setLoading(true)
    try {
      const r = await api.post('/api/auth/reset-password', { token, new_password: form.password })
      navigate('/login', { replace: true, state: { message: r.data.message || 'Contraseña actualizada. Ya puedes iniciar sesión' } })
    } catch (err) {
      if (err.response?.status === 400) { setInvalid(true) }
      else {
        const detail = err.response?.data?.detail
        setError(typeof detail === 'string' ? detail : (detail?.[0]?.msg || 'No se pudo cambiar la contraseña'))
      }
    } finally { setLoading(false) }
  }

  if (invalid) {
    return (
      <AuthCard title="Enlace inválido o vencido">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <p style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            El enlace ya se usó, venció o no es correcto. Solicita uno nuevo para continuar.
          </p>
          <Link to="/forgot-password" className="btn btn-primary" style={{ justifyContent: 'center' }}>Solicitar un enlace nuevo</Link>
          <Link to="/login" style={{ textAlign: 'center', fontSize: 13, color: 'var(--accent)', textDecoration: 'none' }}>
            Volver al inicio de sesión
          </Link>
        </div>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Nueva contraseña" subtitle="Elige una contraseña de 8 a 72 caracteres">
      <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="form-group">
          <label htmlFor="new-password" className="form-label">Nueva contraseña</label>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <input id="new-password" className="form-input" type={show ? 'text' : 'password'} autoFocus required
              autoComplete="new-password" style={{ paddingRight: 40 }}
              value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'}
              style={{ position: 'absolute', right: 12, background: 'none', border: 'none', padding: 0, cursor: 'pointer', display: 'flex', color: 'var(--text-secondary)' }}>
              {show ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
        </div>
        <div className="form-group">
          <label htmlFor="confirm-password" className="form-label">Repite la contraseña</label>
          <input id="confirm-password" className="form-input" type={show ? 'text' : 'password'} required
            autoComplete="new-password" value={form.confirm}
            onChange={e => setForm({ ...form, confirm: e.target.value })} />
          {form.confirm && form.password !== form.confirm &&
            <div style={{ fontSize: 11, color: 'var(--danger)' }}>Las contraseñas no coinciden</div>}
        </div>
        {error && (
          <div style={{
            display: 'flex', alignItems: 'center', gap: 8, padding: '10px 12px', background: 'var(--danger-dim)',
            border: '1px solid var(--danger)', borderRadius: 'var(--radius-sm)', color: 'var(--danger)', fontSize: 13,
          }}>
            <AlertCircle size={15} /> {error}
          </div>
        )}
        <button type="submit" className="btn btn-primary" disabled={loading}
          style={{ width: '100%', justifyContent: 'center', padding: 10 }}>
          <KeyRound size={15} /> {loading ? 'Guardando…' : 'Cambiar contraseña'}
        </button>
      </form>
    </AuthCard>
  )
}
