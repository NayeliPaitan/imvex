import { useEffect, useState } from 'react'
import { Boxes, PlusCircle, X, ArrowUpCircle, ArrowDownCircle, RefreshCw } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'

const TYPE_MAP = {
  in:         { label: 'Entrada',     color: 'var(--success)', icon: ArrowUpCircle },
  out:        { label: 'Salida',      color: 'var(--danger)',  icon: ArrowDownCircle },
  adjustment: { label: 'Ajuste',      color: 'var(--warning)', icon: RefreshCw },
}

// Motivos por tipo de movimiento: [código, etiqueta en español]
const REASONS = {
  in: [
    ['compra', 'Compra'],
    ['devolucion_cliente', 'Devolución de cliente'],
    ['stock_inicial', 'Stock inicial'],
    ['otro', 'Otro'],
  ],
  out: [
    ['venta', 'Venta'],
    ['merma', 'Merma'],
    ['uso_interno', 'Uso interno'],
    ['devolucion_proveedor', 'Devolución a proveedor'],
    ['otro', 'Otro'],
  ],
  adjustment: [['ajuste_conteo', 'Ajuste por conteo']],
}
const REASON_LABELS = Object.fromEntries([...REASONS.in, ...REASONS.out, ...REASONS.adjustment])
const ALL_REASONS = Object.entries(REASON_LABELS)
const PAGE_SIZE = 50
const EMPTY_FORM = { product_id: '', movement_type: 'in', reason_code: 'compra', quantity: '', reason: '' }
const EMPTY_FILTERS = { product_id: '', movement_type: '', reason_code: '', date_from: '', date_to: '' }

const fmtLima = (iso) =>
  new Date(iso).toLocaleString('es-PE', {
    timeZone: 'America/Lima', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })

export default function Inventory() {
  const [movements, setMovements] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(0)
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [products, setProducts] = useState([])
  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const { addToast } = useToast()

  const loadMovements = () => {
    const params = { limit: PAGE_SIZE, offset: page * PAGE_SIZE }
    Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v })
    return api.get('/api/inventory/movements', { params })
      .then(r => { setMovements(r.data.items); setTotal(r.data.total) })
      .catch(() => addToast('No se pudo cargar el historial', 'error'))
  }
  const loadProducts = () => api.get('/api/products').then(r => setProducts(r.data))

  useEffect(() => { loadProducts() }, [])
  useEffect(() => { loadMovements() }, [page, filters])

  const setFilter = (k, v) => { setPage(0); setFilters(f => ({ ...f, [k]: v })) }
  const setType = (type) => setForm(f => ({ ...f, movement_type: type, reason_code: REASONS[type][0][0] }))
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  const save = async () => {
    setSaving(true)
    try {
      await api.post('/api/inventory/movements', {
        product_id: parseInt(form.product_id),
        movement_type: form.movement_type,
        reason_code: form.reason_code,
        quantity: parseInt(form.quantity),
        reason: form.reason.trim() || null,
      })
      addToast(form.movement_type === 'out' && form.reason_code === 'venta'
        ? 'Salida por venta registrada (se creó la venta)' : 'Movimiento registrado', 'success')
      setShowModal(false)
      setForm(EMPTY_FORM)
      loadProducts()
      if (page === 0) loadMovements(); else setPage(0)
    } catch (err) {
      const d = err.response?.data?.detail
      addToast(typeof d === 'string' ? d : 'Error al registrar', 'error')
    } finally { setSaving(false) }
  }

  // Stock level indicator
  const getStockStatus = (p) => {
    if (p.stock === 0) return { label: 'Agotado', cls: 'badge-danger' }
    if (p.stock <= p.stock_minimum) return { label: 'Bajo', cls: 'badge-warning' }
    return { label: 'OK', cls: 'badge-success' }
  }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Inventario</div>
          <div className="page-subtitle">Movimientos y niveles de stock</div>
        </div>
        <button className="btn btn-primary" onClick={() => setShowModal(true)}>
          <PlusCircle size={14} /> Registrar movimiento
        </button>
      </div>

      {/* Stock overview */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 14, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          Estado del stock
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 8 }}>
          {products.map(p => {
            const status = getStockStatus(p)
            return (
              <div key={p.id} style={{
                padding: '10px 12px', background: 'var(--bg-elevated)',
                border: '1px solid var(--border)', borderRadius: 6,
                display: 'flex', alignItems: 'center', gap: 10,
              }}>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 12, fontWeight: 500 }}>{p.name}</div>
                  {p.code && <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{p.code}</div>}
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div className="mono" style={{ fontSize: 16, fontWeight: 700 }}>{p.stock}</div>
                  <span className={`badge ${status.cls}`} style={{ fontSize: 10 }}>{status.label}</span>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Movements history */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ padding: '16px 18px', borderBottom: '1px solid var(--border)', fontWeight: 600, fontSize: 13 }}>
          Historial de movimientos
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', padding: '12px 18px', borderBottom: '1px solid var(--border)', alignItems: 'flex-end' }}>
          <div className="form-group" style={{ minWidth: 180 }}>
            <label className="form-label">Producto</label>
            <select className="form-input" value={filters.product_id} onChange={e => setFilter('product_id', e.target.value)}>
              <option value="">Todos</option>
              {products.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Tipo</label>
            <select className="form-input" value={filters.movement_type} onChange={e => setFilter('movement_type', e.target.value)}>
              <option value="">Todos</option>
              {Object.entries(TYPE_MAP).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Motivo</label>
            <select className="form-input" value={filters.reason_code} onChange={e => setFilter('reason_code', e.target.value)}>
              <option value="">Todos</option>
              {ALL_REASONS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label">Desde</label>
            <input type="date" className="form-input" value={filters.date_from} onChange={e => setFilter('date_from', e.target.value)} />
          </div>
          <div className="form-group">
            <label className="form-label">Hasta</label>
            <input type="date" className="form-input" value={filters.date_to} onChange={e => setFilter('date_to', e.target.value)} />
          </div>
          <button className="btn btn-ghost" onClick={() => { setPage(0); setFilters(EMPTY_FILTERS) }}>Limpiar filtros</button>
        </div>
        {movements.length === 0 ? (
          <div className="empty-state"><Boxes size={32} /><p>Sin movimientos registrados.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Fecha (Lima)</th>
                  <th>Producto</th>
                  <th>Tipo</th>
                  <th>Motivo</th>
                  <th style={{ textAlign: 'right' }}>Cantidad</th>
                  <th style={{ textAlign: 'right' }}>Stock anterior</th>
                  <th style={{ textAlign: 'right' }}>Stock nuevo</th>
                  <th>Usuario</th>
                  <th>Nota</th>
                </tr>
              </thead>
              <tbody>
                {movements.map(m => {
                  const t = TYPE_MAP[m.movement_type] || TYPE_MAP.adjustment
                  const Icon = t.icon
                  return (
                    <tr key={m.id}>
                      <td style={{ fontSize: 12, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>{fmtLima(m.created_at)}</td>
                      <td>
                        <div>{m.product_name}</div>
                        {m.product_code && <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{m.product_code}</div>}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <Icon size={14} color={t.color} />
                          <span style={{ fontSize: 12, color: t.color, fontWeight: 500 }}>{t.label}</span>
                        </div>
                      </td>
                      <td style={{ fontSize: 12 }}>{m.reason_code ? (REASON_LABELS[m.reason_code] || m.reason_code) : 'Sin motivo'}</td>
                      <td style={{ textAlign: 'right' }}>
                        <span className="mono" style={{ color: t.color, fontWeight: 600 }}>
                          {m.movement_type === 'out' ? '-' : m.movement_type === 'adjustment' ? '=' : '+'}{m.quantity}
                        </span>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <span className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{m.previous_stock ?? '—'}</span>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>{m.new_stock ?? '—'}</span>
                      </td>
                      <td style={{ fontSize: 12 }}>{m.user_name || '—'}</td>
                      <td style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{m.reason || '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 18px', borderTop: '1px solid var(--border)', fontSize: 12, color: 'var(--text-secondary)' }}>
          <span>{total} movimiento(s) · Página {page + 1} de {pages}</span>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-ghost btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Anterior</button>
            <button className="btn btn-ghost btn-sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Siguiente</button>
          </div>
        </div>
      </div>

      {/* Movement Modal */}
      {showModal && (
        <div className="modal-overlay" onClick={e => e.target === e.currentTarget && setShowModal(false)}>
          <div className="modal">
            <div className="modal-header">
              <span className="modal-title">Registrar movimiento</span>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setShowModal(false)}><X size={14} /></button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="form-group">
                <label className="form-label">Producto *</label>
                <select className="form-input" value={form.product_id} onChange={e => setForm({ ...form, product_id: e.target.value })}>
                  <option value="">Seleccionar producto...</option>
                  {products.map(p => (
                    <option key={p.id} value={p.id}>{p.name} (Stock: {p.stock})</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Tipo de movimiento *</label>
                <div style={{ display: 'flex', gap: 8 }}>
                  {Object.entries(TYPE_MAP).map(([key, t]) => (
                    <button
                      key={key}
                      className="btn btn-ghost"
                      style={{
                        flex: 1, justifyContent: 'center',
                        borderColor: form.movement_type === key ? t.color : 'var(--border)',
                        color: form.movement_type === key ? t.color : 'var(--text-secondary)',
                        background: form.movement_type === key ? `${t.color}18` : '',
                      }}
                      onClick={() => setType(key)}
                    >
                      <t.icon size={13} />
                      {t.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="form-group">
                <label className="form-label">Motivo *</label>
                <select className="form-input" value={form.reason_code} onChange={e => setForm({ ...form, reason_code: e.target.value })}>
                  {REASONS[form.movement_type].map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
                {form.movement_type === 'out' && form.reason_code === 'venta' && (
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                    Se creará una venta al precio de venta actual del producto y contará como demanda.
                  </div>
                )}
              </div>
              <div className="form-group">
                <label className="form-label">
                  {form.movement_type === 'adjustment' ? 'Nuevo stock total *' : 'Cantidad *'}
                </label>
                <input
                  className="form-input mono" type="number" min="0"
                  value={form.quantity} onChange={e => setForm({ ...form, quantity: e.target.value })}
                  placeholder={form.movement_type === 'adjustment' ? 'Ej: 50 (stock final)' : 'Ej: 10'}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Nota (opcional)</label>
                <input
                  className="form-input" value={form.reason}
                  onChange={e => setForm({ ...form, reason: e.target.value })}
                  placeholder="Ej: N.º de guía, observaciones..."
                />
              </div>
            </div>
            <div className="modal-footer">
              <button className="btn btn-ghost" onClick={() => setShowModal(false)}>Cancelar</button>
              <button
                className="btn btn-primary"
                onClick={save}
                disabled={saving || !form.product_id || !form.quantity}
              >
                {saving ? 'Guardando…' : 'Registrar'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  )
}
