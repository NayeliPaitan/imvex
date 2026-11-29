import { useEffect, useMemo, useState } from 'react'
import { PackageCheck, Pencil, X, Save, RefreshCw, AlertTriangle, Search } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../../hooks/useToast'

const STATUS = {
  ok: { label: 'OK', badge: 'badge-success' },
  insufficient_history: { label: 'Historial insuficiente', badge: 'badge-warning' },
  no_lead_time: { label: 'Sin tiempo de entrega', badge: 'badge-warning' },
}

const errText = (err, fallback) => {
  const d = err.response?.data?.detail
  return typeof d === 'string' ? d : (d?.[0]?.msg || fallback)
}

const num = (v, digits = 2) => (v == null ? '—' : Number(v).toFixed(digits))
const fmtDateTime = (iso) =>
  iso ? new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'

export default function Parameters() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'company_admin'
  const { addToast } = useToast()

  const [rows, setRows] = useState(undefined) // undefined: cargando
  const [statusFilter, setStatusFilter] = useState('')
  const [onlyReorder, setOnlyReorder] = useState(false)
  const [search, setSearch] = useState('')

  // Parámetros generales (solo la administradora)
  const [settings, setSettings] = useState(null)
  const [form, setForm] = useState({ service_level: '', demand_window_days: '', min_history_days: '' })
  const [savingSettings, setSavingSettings] = useState(false)

  // Modal por producto
  const [detail, setDetail] = useState(null)
  const [suppliers, setSuppliers] = useState([])
  const [pform, setPform] = useState({ supplier_id: '', lead_time_override_days: '', service_level: '' })
  const [savingProduct, setSavingProduct] = useState(false)
  const [result, setResult] = useState(null)

  const load = () => api.get('/api/parameters', {
    params: { status: statusFilter || undefined, needs_reorder: onlyReorder ? true : undefined },
    timeout: 60000,
  })
    .then(r => setRows(r.data))
    .catch(err => { setRows([]); addToast(errText(err, 'Error al cargar los parámetros'), 'error') })

  const loadSettings = () => api.get('/api/settings').then(r => {
    setSettings(r.data)
    setForm({
      service_level: String(r.data.service_level),
      demand_window_days: String(r.data.demand_window_days),
      min_history_days: String(r.data.min_history_days),
    })
  }).catch(err => addToast(errText(err, 'Error al cargar los ajustes'), 'error'))

  useEffect(() => { load() }, [statusFilter, onlyReorder])
  useEffect(() => {
    if (isAdmin) {
      loadSettings()
      api.get('/api/suppliers').then(r => setSuppliers(r.data)).catch(() => {})
    }
  }, [isAdmin])

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q || !rows) return rows
    return rows.filter(r => (r.name || '').toLowerCase().includes(q) || (r.code || '').toLowerCase().includes(q))
  }, [rows, search])

  // ── Parámetros generales ──
  const level = parseFloat(form.service_level)
  const win = parseInt(form.demand_window_days, 10)
  const minH = parseInt(form.min_history_days, 10)
  const settingsError =
    !(level >= 0.5 && level <= 0.999) ? 'El nivel de servicio debe estar entre 0.50 y 0.999'
    : !(win >= 30 && win <= 730) ? 'La ventana de demanda debe estar entre 30 y 730 días'
    : !(minH >= 7 && minH <= 365) ? 'El mínimo de días debe estar entre 7 y 365'
    : minH > win ? 'El mínimo de días no puede ser mayor que la ventana de demanda'
    : null

  const saveSettings = async () => {
    setSavingSettings(true)
    try {
      const r = await api.put('/api/settings', {
        service_level: level, demand_window_days: win, min_history_days: minH,
      }, { timeout: 120000 })
      setSettings(r.data)
      addToast(r.data.recalculated_products != null
        ? `Parámetros guardados. Se recalcularon ${r.data.recalculated_products} producto(s)`
        : 'Parámetros guardados (sin cambios que recalcular)', 'success')
      load()
    } catch (err) {
      addToast(errText(err, 'No se pudieron guardar los parámetros'), 'error')
    } finally { setSavingSettings(false) }
  }

  const recalcAll = async () => {
    try {
      const r = await api.post('/api/parameters/recalculate', null, { timeout: 120000 })
      addToast(`Se recalcularon ${r.data.recalculated_products} producto(s)`, 'success')
      load()
    } catch (err) {
      addToast(errText(err, 'No se pudo recalcular'), 'error')
    }
  }

  // ── Modal por producto ──
  const syncProductForm = (d) => setPform({
    supplier_id: d.supplier_id || '',
    lead_time_override_days: d.lead_time_override_days ?? '',
    service_level: d.service_level ?? '',
  })

  const openProduct = async (row) => {
    setResult(null)
    try {
      const r = await api.get(`/api/parameters/${row.product_id}`)
      setDetail(r.data)
      syncProductForm(r.data)
    } catch (err) {
      addToast(errText(err, 'No se pudo abrir el producto'), 'error')
    }
  }

  const ovr = pform.lead_time_override_days === '' ? null : Number(pform.lead_time_override_days)
  const ownLevel = pform.service_level === '' ? null : Number(pform.service_level)
  const productError =
    ovr !== null && !(Number.isInteger(ovr) && ovr >= 1 && ovr <= 365) ? 'El tiempo de entrega propio debe ser un entero entre 1 y 365'
    : ownLevel !== null && !(ownLevel >= 0.5 && ownLevel <= 0.999) ? 'El nivel de servicio debe estar entre 0.50 y 0.999'
    : null

  const saveProduct = async () => {
    setSavingProduct(true)
    try {
      const r = await api.put(`/api/parameters/${detail.product_id}`, {
        supplier_id: pform.supplier_id ? parseInt(pform.supplier_id, 10) : null,
        lead_time_override_days: ovr,
        service_level: ownLevel,
      })
      setDetail(r.data)
      syncProductForm(r.data)
      setResult(r.data)
      addToast('Parámetros del producto guardados y recalculados', 'success')
      load()
    } catch (err) {
      addToast(errText(err, 'No se pudo guardar'), 'error')
    } finally { setSavingProduct(false) }
  }

  const supplierOptions = suppliers.filter(s => s.is_active || (detail && s.id === detail.supplier_id))
  const total = rows ? rows.length : 0
  const toReorder = rows ? rows.filter(r => r.needs_reorder).length : 0

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Stock y reorden</div>
          <div className="page-subtitle">
            Stock de seguridad (SS) y punto de reorden (ROP) por producto · {total} producto(s) · {toReorder} por reponer
          </div>
        </div>
        {isAdmin && (
          <button className="btn btn-ghost" onClick={recalcAll}><RefreshCw size={14} /> Recalcular todo</button>
        )}
      </div>

      {isAdmin && settings && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div style={{ fontWeight: 600, marginBottom: 12 }}>Parámetros generales</div>
          <div className="grid-2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 14, alignItems: 'end' }}>
            <div className="form-group">
              <label className="form-label">Nivel de servicio (0.50 – 0.999)</label>
              <input className="form-input mono" type="number" step="0.001" min="0.5" max="0.999"
                value={form.service_level} onChange={e => setForm({ ...form, service_level: e.target.value })} />
            </div>
            <div className="form-group">
              <label className="form-label">Ventana de demanda (días)</label>
              <input className="form-input mono" type="number" min="30" max="730"
                value={form.demand_window_days} onChange={e => setForm({ ...form, demand_window_days: e.target.value })} />
            </div>
            <div className="form-group">
              <label className="form-label">Mínimo de días de historial</label>
              <input className="form-input mono" type="number" min="7" max="365"
                value={form.min_history_days} onChange={e => setForm({ ...form, min_history_days: e.target.value })} />
            </div>
            <div>
              <button className="btn btn-primary" onClick={saveSettings} disabled={savingSettings || !!settingsError}>
                <Save size={14} /> {savingSettings ? 'Recalculando…' : 'Guardar y recalcular'}
              </button>
            </div>
          </div>
          {settingsError && <div style={{ fontSize: 12, color: 'var(--danger)', marginTop: 8 }}>{settingsError}</div>}
        </div>
      )}

      <div className="flex-row" style={{ marginBottom: 16, gap: 10, flexWrap: 'wrap' }}>
        <div style={{ position: 'relative', flex: 1, maxWidth: 320 }}>
          <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
          <input className="form-input" style={{ paddingLeft: 32 }} placeholder="Buscar por nombre o código…"
            value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <select className="form-input" style={{ width: 220 }} value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
          <option value="">Todos los estados</option>
          <option value="ok">OK</option>
          <option value="insufficient_history">Historial insuficiente</option>
          <option value="no_lead_time">Sin tiempo de entrega</option>
        </select>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, color: 'var(--text-secondary)', cursor: 'pointer', whiteSpace: 'nowrap' }}>
          <input type="checkbox" checked={onlyReorder} onChange={e => setOnlyReorder(e.target.checked)} />
          Solo productos por reponer
        </label>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {rows === undefined ? (
          <div className="empty-state"><p>Cargando…</p></div>
        ) : !visible || visible.length === 0 ? (
          <div className="empty-state"><PackageCheck size={32} /><p>Sin productos para mostrar.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Producto</th>
                  <th>Proveedor</th>
                  <th style={{ textAlign: 'right' }}>Entrega (días)</th>
                  <th style={{ textAlign: 'right' }}>Nivel de servicio</th>
                  <th style={{ textAlign: 'right' }}>Demanda prom.</th>
                  <th style={{ textAlign: 'right' }}>Desv.</th>
                  <th style={{ textAlign: 'right' }}>Historial (días)</th>
                  <th style={{ textAlign: 'right' }}>SS</th>
                  <th style={{ textAlign: 'right' }}>ROP</th>
                  <th style={{ textAlign: 'right' }}>Stock</th>
                  <th style={{ textAlign: 'center' }}>Reposición</th>
                  <th>Estado</th>
                  {isAdmin && <th></th>}
                </tr>
              </thead>
              <tbody>
                {visible.map(r => {
                  const st = STATUS[r.status] || { label: '—', badge: 'badge-info' }
                  return (
                    <tr key={r.product_id} style={r.needs_reorder ? { background: 'var(--danger-dim)' } : undefined}>
                      <td>
                        <div style={{ fontWeight: 500 }}>{r.name}</div>
                        <div className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>{r.code || '—'}</div>
                      </td>
                      <td>{r.supplier_name || <span style={{ color: 'var(--text-muted)' }}>—</span>}</td>
                      <td style={{ textAlign: 'right' }}>
                        <span className="mono">{r.lead_time_used ?? '—'}</span>
                        {r.lead_time_override_days != null && <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>propio</div>}
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <span className="mono">{num(r.service_level_used, 3)}</span>
                        {r.service_level != null && <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>propio</div>}
                      </td>
                      <td style={{ textAlign: 'right' }}><span className="mono">{num(r.avg_daily_demand)}</span></td>
                      <td style={{ textAlign: 'right' }}><span className="mono">{num(r.demand_std)}</span></td>
                      <td style={{ textAlign: 'right' }}><span className="mono">{r.history_days ?? '—'}</span></td>
                      <td style={{ textAlign: 'right' }}><span className="mono">{num(r.safety_stock)}</span></td>
                      <td style={{ textAlign: 'right' }}><span className="mono" style={{ fontWeight: 600 }}>{num(r.reorder_point)}</span></td>
                      <td style={{ textAlign: 'right' }}><span className="mono">{r.stock}</span></td>
                      <td style={{ textAlign: 'center' }}>
                        {r.reorder_point == null
                          ? <span style={{ color: 'var(--text-muted)' }}>—</span>
                          : r.needs_reorder
                            ? <span className="badge badge-danger"><AlertTriangle size={10} style={{ marginRight: 3 }} />Reponer</span>
                            : <span className="badge badge-success">Suficiente</span>}
                      </td>
                      <td><span className={`badge ${st.badge}`}>{st.label}</span></td>
                      {isAdmin && (
                        <td>
                          <button className="btn btn-ghost btn-icon btn-sm" title="Configurar" onClick={() => openProduct(r)}><Pencil size={12} /></button>
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {detail && (
        <div className="modal-overlay" onClick={e => e.target === e.currentTarget && setDetail(null)}>
          <div className="modal" style={{ maxWidth: 600 }}>
            <div className="modal-header">
              <span className="modal-title">{detail.name} <span className="mono" style={{ fontSize: 12, color: 'var(--text-muted)' }}>{detail.code}</span></span>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setDetail(null)}><X size={14} /></button>
            </div>

            {detail.status !== 'ok' && detail.message && (
              <div style={{ display: 'flex', gap: 8, padding: 10, marginBottom: 14, borderRadius: 8, background: 'var(--warning-dim)', color: 'var(--warning)', fontSize: 13 }}>
                <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
                <span>{detail.message}</span>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="form-group">
                <label className="form-label">Proveedor</label>
                <select className="form-input" value={pform.supplier_id} onChange={e => setPform({ ...pform, supplier_id: e.target.value })}>
                  <option value="">Sin proveedor</option>
                  {supplierOptions.map(s => <option key={s.id} value={s.id}>{s.name} ({s.lead_time_days} día(s))</option>)}
                </select>
              </div>
              <div className="grid-2">
                <div className="form-group">
                  <label className="form-label">Tiempo de entrega propio (días)</label>
                  <input className="form-input mono" type="number" min="1" max="365" placeholder="Usar el del proveedor"
                    value={pform.lead_time_override_days} onChange={e => setPform({ ...pform, lead_time_override_days: e.target.value })} />
                </div>
                <div className="form-group">
                  <label className="form-label">Nivel de servicio propio</label>
                  <input className="form-input mono" type="number" step="0.001" min="0.5" max="0.999"
                    placeholder={`Usar el de la empresa (${detail.company_service_level})`}
                    value={pform.service_level} onChange={e => setPform({ ...pform, service_level: e.target.value })} />
                </div>
              </div>
              {productError && <div style={{ fontSize: 12, color: 'var(--danger)' }}>{productError}</div>}

              <div className="grid-2" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
                <div className="form-group">
                  <label className="form-label">Demanda promedio</label>
                  <input className="form-input mono" disabled value={num(detail.avg_daily_demand, 4)} readOnly />
                </div>
                <div className="form-group">
                  <label className="form-label">Desviación estándar</label>
                  <input className="form-input mono" disabled value={num(detail.demand_std, 4)} readOnly />
                </div>
                <div className="form-group">
                  <label className="form-label">Días de historial</label>
                  <input className="form-input mono" disabled value={detail.history_days ?? '—'} readOnly />
                </div>
              </div>

              <div style={{ padding: 12, borderRadius: 8, background: 'var(--accent-dim)' }}>
                <div style={{ display: 'flex', gap: 24, marginBottom: 8 }}>
                  <div><div className="stat-label">Stock de seguridad</div><div className="stat-value" style={{ fontSize: 20 }}>{num(detail.safety_stock)}</div></div>
                  <div><div className="stat-label">Punto de reorden</div><div className="stat-value" style={{ fontSize: 20 }}>{num(detail.reorder_point)}</div></div>
                  <div><div className="stat-label">Stock actual</div><div className="stat-value" style={{ fontSize: 20 }}>{detail.stock}</div></div>
                </div>
                {detail.expressions?.safety_stock ? (
                  <div className="mono" style={{ fontSize: 12, lineHeight: 1.8 }}>
                    <div>{detail.expressions.safety_stock}</div>
                    <div>{detail.expressions.reorder_point}</div>
                  </div>
                ) : (
                  <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>Sin valores: el producto no es calculable todavía.</div>
                )}
                {detail.calculated_at && <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>Calculado: {fmtDateTime(detail.calculated_at)}</div>}
              </div>
              {result && <div style={{ fontSize: 12, color: 'var(--success)' }}>Guardado y recalculado correctamente.</div>}
            </div>

            <div className="modal-footer">
              <button className="btn btn-ghost" onClick={() => setDetail(null)}>Cerrar</button>
              <button className="btn btn-primary" onClick={saveProduct} disabled={savingProduct || !!productError}>
                {savingProduct ? 'Guardando…' : 'Guardar y recalcular'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  )
}
