import { useEffect, useState } from 'react'
import { Truck, PlusCircle, Pencil, Power, X } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../../hooks/useToast'

const EMPTY = { name: '', ruc: '', contact_name: '', phone: '', email: '', lead_time_days: '' }

const errText = (err, fallback) => {
  const d = err.response?.data?.detail
  return typeof d === 'string' ? d : (d?.[0]?.msg || fallback)
}

export default function Suppliers() {
  const { user } = useAuth()
  const canWrite = user?.role === 'company_admin'
  const [suppliers, setSuppliers] = useState([])
  const [showModal, setShowModal] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const { addToast } = useToast()

  const load = () => api.get('/api/suppliers')
    .then(r => setSuppliers(r.data))
    .catch(err => addToast(errText(err, 'Error al cargar proveedores'), 'error'))

  useEffect(() => { load() }, [])

  const openCreate = () => { setEditing(null); setForm(EMPTY); setShowModal(true) }
  const openEdit = (s) => {
    setEditing(s)
    setForm({
      name: s.name, ruc: s.ruc || '', contact_name: s.contact_name || '', phone: s.phone || '',
      email: s.email || '', lead_time_days: s.lead_time_days,
    })
    setShowModal(true)
  }

  const leadValid = /^\d+$/.test(String(form.lead_time_days)) && +form.lead_time_days >= 1 && +form.lead_time_days <= 365

  const save = async () => {
    setSaving(true)
    try {
      const payload = {
        name: form.name.trim(),
        ruc: form.ruc.trim() || null,
        contact_name: form.contact_name.trim() || null,
        phone: form.phone.trim() || null,
        email: form.email.trim() || null,
        lead_time_days: parseInt(form.lead_time_days, 10),
      }
      if (editing) {
        await api.put(`/api/suppliers/${editing.id}`, payload)
        addToast('Proveedor actualizado', 'success')
      } else {
        await api.post('/api/suppliers', payload)
        addToast('Proveedor creado', 'success')
      }
      setShowModal(false)
      load()
    } catch (err) {
      addToast(errText(err, 'Error al guardar'), 'error')
    } finally { setSaving(false) }
  }

  const toggle = async (s) => {
    const next = !s.is_active
    const msg = next
      ? `¿Reactivar a «${s.name}»?`
      : `¿Desactivar a «${s.name}»? Dejará de poder asignarse a productos nuevos; los productos que ya lo tienen lo conservan.`
    if (!confirm(msg)) return
    try {
      await api.put(`/api/suppliers/${s.id}`, { is_active: next })
      addToast(next ? 'Proveedor reactivado' : 'Proveedor desactivado', 'success')
      load()
    } catch (err) {
      addToast(errText(err, 'No se pudo cambiar el estado'), 'error')
    }
  }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Proveedores</div>
          <div className="page-subtitle">{suppliers.length} proveedor(es) · el tiempo de entrega se usa para calcular el punto de reorden</div>
        </div>
        {canWrite && <button className="btn btn-primary" onClick={openCreate}><PlusCircle size={14} /> Nuevo proveedor</button>}
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {suppliers.length === 0 ? (
          <div className="empty-state"><Truck size={32} /><p>Sin proveedores registrados.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Razón social</th>
                  <th>RUC</th>
                  <th>Contacto</th>
                  <th style={{ textAlign: 'right' }}>Entrega (días)</th>
                  <th style={{ textAlign: 'center' }}>Productos</th>
                  <th style={{ textAlign: 'center' }}>Estado</th>
                  {canWrite && <th></th>}
                </tr>
              </thead>
              <tbody>
                {suppliers.map(s => (
                  <tr key={s.id} style={s.is_active ? undefined : { opacity: 0.6 }}>
                    <td style={{ fontWeight: 500 }}>{s.name}</td>
                    <td><span className="mono" style={{ fontSize: 12 }}>{s.ruc || '—'}</span></td>
                    <td>
                      <div>{s.contact_name || '—'}</div>
                      {(s.phone || s.email) && <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{[s.phone, s.email].filter(Boolean).join(' · ')}</div>}
                    </td>
                    <td style={{ textAlign: 'right' }}><span className="mono">{s.lead_time_days}</span></td>
                    <td style={{ textAlign: 'center' }}><span className="mono">{s.active_products}</span></td>
                    <td style={{ textAlign: 'center' }}>
                      <span className={`badge ${s.is_active ? 'badge-success' : 'badge-danger'}`}>{s.is_active ? 'Activo' : 'Inactivo'}</span>
                    </td>
                    {canWrite && (
                      <td>
                        <div style={{ display: 'flex', gap: 4, justifyContent: 'flex-end' }}>
                          <button className="btn btn-ghost btn-icon btn-sm" title="Editar" onClick={() => openEdit(s)}><Pencil size={12} /></button>
                          <button className="btn btn-ghost btn-icon btn-sm" title={s.is_active ? 'Desactivar' : 'Reactivar'}
                            style={{ color: s.is_active ? 'var(--danger)' : 'var(--success)' }} onClick={() => toggle(s)}><Power size={12} /></button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <div className="modal-overlay" onClick={e => e.target === e.currentTarget && setShowModal(false)}>
          <div className="modal" style={{ maxWidth: 520 }}>
            <div className="modal-header">
              <span className="modal-title">{editing ? 'Editar proveedor' : 'Nuevo proveedor'}</span>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setShowModal(false)}><X size={14} /></button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="form-group">
                <label className="form-label">Razón social *</label>
                <input className="form-input" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="Textiles del Sur S.A.C." maxLength={200} />
              </div>
              <div className="grid-2">
                <div className="form-group">
                  <label className="form-label">RUC</label>
                  <input className="form-input mono" value={form.ruc} onChange={e => setForm({ ...form, ruc: e.target.value })} placeholder="11 dígitos" maxLength={11} />
                </div>
                <div className="form-group">
                  <label className="form-label">Tiempo de entrega (días) *</label>
                  <input className="form-input mono" type="number" min="1" max="365" value={form.lead_time_days}
                    onChange={e => setForm({ ...form, lead_time_days: e.target.value })} placeholder="1 a 365" />
                </div>
              </div>
              <div className="grid-2">
                <div className="form-group">
                  <label className="form-label">Contacto</label>
                  <input className="form-input" value={form.contact_name} onChange={e => setForm({ ...form, contact_name: e.target.value })} maxLength={150} />
                </div>
                <div className="form-group">
                  <label className="form-label">Teléfono</label>
                  <input className="form-input" value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} maxLength={30} />
                </div>
              </div>
              <div className="form-group">
                <label className="form-label">Correo</label>
                <input className="form-input" type="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} maxLength={150} />
              </div>
            </div>
            <div className="modal-footer">
              <button className="btn btn-ghost" onClick={() => setShowModal(false)}>Cancelar</button>
              <button className="btn btn-primary" onClick={save} disabled={saving || !form.name.trim() || !leadValid}>
                {saving ? 'Guardando…' : editing ? 'Actualizar' : 'Crear proveedor'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  )
}
