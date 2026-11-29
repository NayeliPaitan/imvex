import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BookOpen } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'

const REASONS = {
  stock_inicial: 'Stock inicial', compra: 'Compra', devolucion_cliente: 'Devolución de cliente', venta: 'Venta',
  merma: 'Merma', uso_interno: 'Uso interno', devolucion_proveedor: 'Devolución a proveedor',
  ajuste_conteo: 'Ajuste por conteo', otro: 'Otro',
}
const TYPES = { in: 'Entrada', out: 'Salida', adjustment: 'Ajuste' }

const fmtDateTime = (iso) =>
  new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })

export default function Kardex() {
  const [params, setParams] = useSearchParams()
  const [products, setProducts] = useState([])
  const [productId, setProductId] = useState(params.get('product') || '')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const { addToast } = useToast()

  useEffect(() => {
    api.get('/api/products')
      .then(r => setProducts(r.data))
      .catch(() => addToast('Error al cargar productos', 'error'))
  }, [])

  useEffect(() => {
    if (!productId) { setData(null); return }
    setLoading(true)
    api.get(`/api/inventory/kardex/${productId}`, {
      params: { date_from: dateFrom || undefined, date_to: dateTo || undefined },
    })
      .then(r => setData(r.data))
      .catch(err => {
        setData(null)
        const d = err.response?.data?.detail
        addToast(typeof d === 'string' ? d : 'Error al cargar el kardex', 'error')
      })
      .finally(() => setLoading(false))
  }, [productId, dateFrom, dateTo])

  const pick = (id) => {
    setProductId(id)
    setParams(id ? { product: id } : {}, { replace: true })
  }

  const rangeInvalid = dateFrom && dateTo && dateTo < dateFrom
  const right = { textAlign: 'right' }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Kardex</div>
          <div className="page-subtitle">Entradas, salidas y saldo por producto (hora de Lima)</div>
        </div>
      </div>

      <div className="flex-row" style={{ marginBottom: 16, gap: 10, flexWrap: 'wrap', alignItems: 'flex-end' }}>
        <div className="form-group" style={{ minWidth: 280, flex: 1, maxWidth: 420 }}>
          <label className="form-label">Producto</label>
          <select className="form-input" value={productId} onChange={e => pick(e.target.value)}>
            <option value="">Selecciona un producto…</option>
            {products.map(p => <option key={p.id} value={p.id}>{p.code} — {p.name}</option>)}
            {/* producto abierto desde un enlace que ya no está activo */}
            {productId && !products.some(p => String(p.id) === String(productId)) && data &&
              <option value={productId}>{data.product.code} — {data.product.name} (eliminado)</option>}
          </select>
        </div>
        <div className="form-group">
          <label className="form-label">Desde</label>
          <input type="date" className="form-input" value={dateFrom} onChange={e => setDateFrom(e.target.value)} />
        </div>
        <div className="form-group">
          <label className="form-label">Hasta</label>
          <input type="date" className="form-input" value={dateTo} onChange={e => setDateTo(e.target.value)} />
        </div>
        {(dateFrom || dateTo) && <button className="btn btn-ghost" onClick={() => { setDateFrom(''); setDateTo('') }}>Limpiar fechas</button>}
      </div>
      {rangeInvalid && <div style={{ color: 'var(--danger)', fontSize: 13, marginBottom: 12 }}>La fecha final no puede ser anterior a la inicial.</div>}

      {!productId ? (
        <div className="card"><div className="empty-state"><BookOpen size={32} /><p>Elige un producto para ver su kardex.</p></div></div>
      ) : data && !rangeInvalid && (
        <>
          <div className="stats-grid" style={{ marginBottom: 16 }}>
            <div className="stat-card"><div className="stat-label">Saldo inicial</div><div className="stat-value">{data.saldo_inicial}</div></div>
            <div className="stat-card"><div className="stat-label">Entradas</div><div className="stat-value" style={{ color: 'var(--success)' }}>{data.total_entradas}</div></div>
            <div className="stat-card"><div className="stat-label">Salidas</div><div className="stat-value" style={{ color: 'var(--danger)' }}>{data.total_salidas}</div></div>
            <div className="stat-card"><div className="stat-label">Saldo final</div><div className="stat-value">{data.saldo_final}</div>
              <div className="stat-sub">{data.product.unit}</div></div>
          </div>
          <div className="card" style={{ padding: 0, overflow: 'hidden', opacity: loading ? 0.6 : 1 }}>
            {data.rows.length === 0 ? (
              <div className="empty-state"><BookOpen size={32} /><p>Sin movimientos en este rango.</p></div>
            ) : (
              <div className="table-container">
                <table>
                  <thead>
                    <tr>
                      <th>Fecha</th><th>Tipo</th><th>Motivo</th><th>Documento</th>
                      <th style={right}>Entrada</th><th style={right}>Salida</th><th style={right}>Saldo</th>
                      <th>Usuario</th><th>Nota</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td colSpan={6} style={{ color: 'var(--text-muted)', fontStyle: 'italic' }}>Saldo inicial</td>
                      <td style={right}><span className="mono" style={{ fontWeight: 600 }}>{data.saldo_inicial}</span></td>
                      <td colSpan={2}></td>
                    </tr>
                    {data.rows.map(m => (
                      <tr key={m.id}>
                        <td style={{ whiteSpace: 'nowrap', fontSize: 12 }}>{fmtDateTime(m.date)}</td>
                        <td>
                          <span className={`badge ${m.movement_type === 'in' ? 'badge-success' : m.movement_type === 'out' ? 'badge-danger' : 'badge-info'}`}>
                            {TYPES[m.movement_type] || m.movement_type}
                          </span>
                        </td>
                        <td>{REASONS[m.reason_code] || m.reason_code || '—'}</td>
                        <td><span className="mono" style={{ fontSize: 12 }}>{m.document || '—'}</span></td>
                        <td style={right}><span className="mono" style={{ color: m.entrada ? 'var(--success)' : 'var(--text-muted)' }}>{m.entrada || '—'}</span></td>
                        <td style={right}><span className="mono" style={{ color: m.salida ? 'var(--danger)' : 'var(--text-muted)' }}>{m.salida || '—'}</span></td>
                        <td style={right}><span className="mono" style={{ fontWeight: 600 }}>{m.saldo}</span></td>
                        <td>{m.user_name || '—'}</td>
                        <td style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{m.note || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </Layout>
  )
}
