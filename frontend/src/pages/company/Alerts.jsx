import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Bell, CheckCheck, Check } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../../hooks/useToast'

const PAGE = 50
const fmtDateTime = (iso) =>
  iso ? new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'

export default function Alerts() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'company_admin'
  const { addToast } = useToast()
  const [tab, setTab] = useState('reorder')            // reorder | dead_stock
  const [status, setStatus] = useState('unread')       // unread | all
  const [data, setData] = useState({ total: 0, items: [] })
  const [summary, setSummary] = useState({ unread_total: 0, unread_reorder: 0, unread_dead_stock: 0 })
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    setLoading(true)
    const params = { type: tab, status, limit: PAGE, offset, include_resolved: status === 'all' }
    return Promise.all([
      api.get('/api/alerts', { params }).then(r => setData(r.data)),
      api.get('/api/alerts/summary').then(r => setSummary(r.data)),
    ]).catch(err => addToast(err.response?.data?.detail || 'Error al cargar las alertas', 'error'))
      .finally(() => setLoading(false))
  }, [tab, status, offset])

  useEffect(() => { load() }, [load])

  const changeTab = (t) => { setTab(t); setOffset(0) }
  const changeStatus = (s) => { setStatus(s); setOffset(0) }

  const markRead = async (id) => {
    try { await api.put(`/api/alerts/${id}/read`); load() }
    catch (err) { addToast(err.response?.data?.detail || 'No se pudo marcar la alerta', 'error') }
  }
  const markAll = async () => {
    try {
      const r = await api.post('/api/alerts/read-all', null, { params: { type: tab } })
      addToast(`${r.data.marked} alerta(s) marcadas como leídas`, 'success')
      load()
    } catch (err) { addToast(err.response?.data?.detail || 'No se pudieron marcar las alertas', 'error') }
  }

  const tabs = [{ key: 'reorder', label: 'Reposición', n: summary.unread_reorder }]
  if (isAdmin) tabs.push({ key: 'dead_stock', label: 'Stock muerto', n: summary.unread_dead_stock })
  const unreadInTab = tab === 'reorder' ? summary.unread_reorder : summary.unread_dead_stock

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Alertas</div>
          <div className="page-subtitle">Reposición (stock en o bajo el punto de reorden) y, para la administradora, stock muerto</div>
        </div>
        <button className="btn btn-primary" onClick={markAll} disabled={unreadInTab === 0}>
          <CheckCheck size={14} /> Marcar todas
        </button>
      </div>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 16, alignItems: 'center' }}>
        {tabs.map(t => (
          <button key={t.key} className={`btn ${tab === t.key ? 'btn-primary' : 'btn-ghost'}`} onClick={() => changeTab(t.key)}>
            {t.label}{t.n > 0 && <span className="badge badge-danger" style={{ marginLeft: 6 }}>{t.n}</span>}
          </button>
        ))}
        <span style={{ flex: 1 }} />
        {[{ key: 'unread', label: 'No leídas' }, { key: 'all', label: 'Todas' }].map(f => (
          <button key={f.key} className={`btn btn-sm ${status === f.key ? 'btn-primary' : 'btn-ghost'}`} onClick={() => changeStatus(f.key)}>
            {f.label}
          </button>
        ))}
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {loading && data.items.length === 0 ? (
          <div className="empty-state"><p>Cargando…</p></div>
        ) : data.items.length === 0 ? (
          <div className="empty-state"><Bell size={32} /><p>{status === 'unread' ? 'No hay alertas sin leer.' : 'No hay alertas.'}</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Fecha</th><th>Producto</th><th>Detalle</th><th>Estado</th><th></th>
                </tr>
              </thead>
              <tbody>
                {data.items.map(a => (
                  <tr key={a.id} style={{ opacity: a.is_resolved ? 0.6 : 1, fontWeight: a.is_read ? 400 : 600 }}>
                    <td style={{ fontSize: 12, whiteSpace: 'nowrap' }}>{fmtDateTime(a.created_at)}</td>
                    <td>
                      <Link to={`/company/kardex?product=${a.product_id}`} style={{ color: 'var(--accent)' }} title="Ver kardex">
                        <span className="mono" style={{ fontSize: 12 }}>{a.product_code || '—'}</span> {a.product_name}
                      </Link>
                    </td>
                    <td style={{ fontSize: 13 }}>{a.message}</td>
                    <td style={{ fontSize: 12 }}>
                      {a.is_resolved
                        ? <span className="badge badge-success" title={`Resuelta: ${fmtDateTime(a.resolved_at)}`}>Resuelta</span>
                        : <span className="badge badge-warning">Abierta</span>}
                      {' '}
                      {a.is_read
                        ? <span style={{ color: 'var(--text-muted)' }} title={`${a.read_by_name || ''} · ${fmtDateTime(a.read_at)}`}>Leída</span>
                        : <span className="badge badge-danger">Nueva</span>}
                    </td>
                    <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                      {!a.is_read && (
                        <button className="btn btn-ghost btn-sm" onClick={() => markRead(a.id)}>
                          <Check size={13} /> Marcar como leída
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data.total > PAGE && (
        <div style={{ display: 'flex', gap: 8, justifyContent: 'center', alignItems: 'center', marginTop: 12 }}>
          <button className="btn btn-ghost btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Anterior</button>
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
            {offset + 1}–{Math.min(offset + PAGE, data.total)} de {data.total}
          </span>
          <button className="btn btn-ghost btn-sm" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Siguiente</button>
        </div>
      )}
    </Layout>
  )
}
