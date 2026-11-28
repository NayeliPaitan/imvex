import { useEffect, useState } from 'react'
import { UserCog, PlusCircle, Pencil, KeyRound, UserX, UserCheck, X } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../../hooks/useToast'

const ROLE_LABELS = {
  company_admin: 'Administrador',
  inventory_manager: 'Encargado de inventario',
  company_user: 'Cajero',
}
const ROLE_BADGE = {
  company_admin: 'badge-accent',
  inventory_manager: 'badge-info',
  company_user: 'badge-success',
}

const EMPTY = { username: '', full_name: '', email: '', role: 'company_user', password: '' }

function errorText(err, fallback) {
  const d = err.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace(/^Value error, /, '')
  return fallback
}

export default function Users() {
  const { user: me } = useAuth()
  const { addToast } = useToast()
  const [users, setUsers] = useState([])
  const [showModal, setShowModal] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [resetTarget, setResetTarget] = useState(null)
  const [newPassword, setNewPassword] = useState('')

  const load = () => api.get('/api/company/users')
    .then(r => setUsers(r.data))
    .catch(err => addToast(errorText(err, 'Error al cargar usuarios'), 'error'))
  useEffect(() => { load() }, [])

  const openCreate = () => { setEditing(null); setForm(EMPTY); setShowModal(true) }
  const openEdit = (u) => {
    setEditing(u)
    setForm({ username: u.username, full_name: u.full_name || '', email: u.email, role: u.role, password: '' })
    setShowModal(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      if (editing) {
        await api.put(`/api/company/users/${editing.id}`, {
          full_name: form.full_name, email: form.email, role: form.role,
        })
        addToast('Usuario actualizado', 'success')
      } else {
        await api.post('/api/company/users', form)
        addToast('Usuario creado', 'success')
      }
      setShowModal(false)
      load()
    } catch (err) {
      addToast(errorText(err, 'Error al guardar'), 'error')
    } finally { setSaving(false) }
  }

  const toggleActive = async (u) => {
    const action = u.is_active ? 'desactivar' : 'activar'
    if (!confirm(`¿Seguro que deseas ${action} a "${u.full_name || u.username}"?`)) return
    try {
      await api.put(`/api/company/users/${u.id}`, { is_active: !u.is_active })
      addToast(u.is_active ? 'Usuario desactivado' : 'Usuario activado', 'success')
      load()
    } catch (err) {
      addToast(errorText(err, 'No se pudo cambiar el estado'), 'error')
    }
  }

  const resetPassword = async () => {
    setSaving(true)
    try {
      await api.post(`/api/company/users/${resetTarget.id}/reset-password`, { new_password: newPassword })
      addToast('Contraseña restablecida', 'success')
      setResetTarget(null)
      setNewPassword('')
    } catch (err) {
      addToast(errorText(err, 'No se pudo restablecer la contraseña'), 'error')
    } finally { setSaving(false) }
  }

  const canSave = editing
    ? form.email.trim() !== ''
    : form.username.trim().length >= 3 && form.email.trim() !== '' && form.password.length >= 8

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Usuarios</div>
          <div className="page-subtitle">{users.length} usuario(s) en tu empresa</div>
        </div>
        <button className="btn btn-primary" onClick={openCreate}><PlusCircle size={14} /> Nuevo usuario</button>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {users.length === 0 ? (
          <div className="empty-state"><UserCog size={32} /><p>Sin usuarios.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Nombre</th>
                  <th>Usuario</th>
                  <th>Correo</th>
                  <th>Rol</th>
                  <th>Estado</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {users.map(u => (
                  <tr key={u.id} style={{ opacity: u.is_active ? 1 : 0.6 }}>
                    <td style={{ fontWeight: 500 }}>{u.full_name || '—'}</td>
                    <td><span className="mono" style={{ fontSize: 12 }}>{u.username}</span></td>
                    <td style={{ fontSize: 13 }}>{u.email}</td>
                    <td><span className={`badge ${ROLE_BADGE[u.role] || 'badge-info'}`}>{ROLE_LABELS[u.role] || u.role}</span></td>
                    <td>
                      <span className={`badge ${u.is_active ? 'badge-success' : 'badge-danger'}`}>
                        {u.is_active ? 'Activo' : 'Inactivo'}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 4, justifyContent: 'flex-end' }}>
                        <button className="btn btn-ghost btn-icon btn-sm" title="Editar" onClick={() => openEdit(u)}>
                          <Pencil size={12} />
                        </button>
                        <button className="btn btn-ghost btn-icon btn-sm" title="Restablecer contraseña"
                          onClick={() => { setResetTarget(u); setNewPassword('') }}>
                          <KeyRound size={12} />
                        </button>
                        {u.id !== me?.id && (
                          <button className="btn btn-ghost btn-icon btn-sm"
                            title={u.is_active ? 'Desactivar' : 'Activar'}
                            style={{ color: u.is_active ? 'var(--danger)' : 'var(--success)' }}
                            onClick={() => toggleActive(u)}>
                            {u.is_active ? <UserX size={12} /> : <UserCheck size={12} />}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <div className="modal-overlay" onClick={e => e.target === e.currentTarget && setShowModal(false)}>
          <div className="modal" style={{ maxWidth: 480 }}>
            <div className="modal-header">
              <span className="modal-title">{editing ? 'Editar usuario' : 'Nuevo usuario'}</span>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setShowModal(false)}><X size={14} /></button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="form-group">
                <label className="form-label">Usuario *</label>
                <input className="form-input mono" value={form.username} disabled={!!editing}
                  onChange={e => setForm({ ...form, username: e.target.value })} placeholder="minimo 3 caracteres" autoFocus={!editing} />
              </div>
              <div className="form-group">
                <label className="form-label">Nombre completo</label>
                <input className="form-input" value={form.full_name}
                  onChange={e => setForm({ ...form, full_name: e.target.value })} placeholder="Nombre Apellido" />
              </div>
              <div className="form-group">
                <label className="form-label">Correo *</label>
                <input className="form-input" type="email" value={form.email}
                  onChange={e => setForm({ ...form, email: e.target.value })} placeholder="correo@empresa.com" />
              </div>
              <div className="form-group">
                <label className="form-label">Rol</label>
                <select className="form-input" value={form.role}
                  disabled={editing && editing.id === me?.id}
                  onChange={e => setForm({ ...form, role: e.target.value })}>
                  {Object.entries(ROLE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
                {editing && editing.id === me?.id && (
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                    No puedes cambiar tu propio rol.
                  </div>
                )}
              </div>
              {!editing && (
                <div className="form-group">
                  <label className="form-label">Contraseña * (8 a 72 caracteres)</label>
                  <input className="form-input" type="password" value={form.password}
                    onChange={e => setForm({ ...form, password: e.target.value })} />
                </div>
              )}
            </div>
            <div className="modal-footer">
              <button className="btn btn-ghost" onClick={() => setShowModal(false)}>Cancelar</button>
              <button className="btn btn-primary" onClick={save} disabled={saving || !canSave}>
                {saving ? 'Guardando…' : editing ? 'Actualizar' : 'Crear usuario'}
              </button>
            </div>
          </div>
        </div>
      )}

      {resetTarget && (
        <div className="modal-overlay" onClick={e => e.target === e.currentTarget && setResetTarget(null)}>
          <div className="modal" style={{ maxWidth: 400 }}>
            <div className="modal-header">
              <span className="modal-title">Restablecer contraseña</span>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setResetTarget(null)}><X size={14} /></button>
            </div>
            <div className="form-group">
              <label className="form-label">Nueva contraseña para {resetTarget.full_name || resetTarget.username}</label>
              <input className="form-input" type="password" value={newPassword} autoFocus
                onChange={e => setNewPassword(e.target.value)} placeholder="8 a 72 caracteres" />
            </div>
            <div className="modal-footer">
              <button className="btn btn-ghost" onClick={() => setResetTarget(null)}>Cancelar</button>
              <button className="btn btn-primary" onClick={resetPassword}
                disabled={saving || newPassword.length < 8 || newPassword.length > 72}>
                {saving ? 'Guardando…' : 'Restablecer'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  )
}
