import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Archive, Save, AlertTriangle } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'

const THRESHOLDS = [90, 180, 365]
const TRIGGERS = { manual: 'Manual', scheduled: 'Automática' }
const ABC_BADGE = { A: 'badge-success', B: 'badge-warning', C: 'badge-danger' }

const fmtDateTime = (iso) =>
  iso ? new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'
const fmtDay = (iso) => iso ? new Date(iso + 'T12:00:00').toLocaleDateString('es-PE', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
const money = (n) => `S/ ${Number(n).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

export default function DeadStock() {
  const { addToast } = useToast()
  const [threshold, setThreshold] = useState(null)   // null hasta conocer el de la empresa
  const [analysis, setAnalysis] = useState(null)
  const [lastRun, setLastRun] = useState(undefined)  // undefined: cargando; null: ninguna
  const [busy, setBusy] = useState(false)

  const loadRuns = () => api.get('/api/dead-stock/runs').then(r => setLastRun(r.data[0] || null)).catch(() => setLastRun(null))

  const loadAnalysis = useCallback((t) => {
    setAnalysis(null)
    api.get('/api/dead-stock', { params: t ? { threshold: t } : {} })
      .then(r => { setAnalysis(r.data); if (!t) setThreshold(r.data.threshold_days) })
      .catch(err => addToast(err.response?.data?.detail || 'Error al cargar el análisis', 'error'))
  }, [])

  useEffect(() => { loadAnalysis(null); loadRuns() }, [])

  const pick = (t) => { setThreshold(t); loadAnalysis(t) }

  const register = async () => {
    setBusy(true)
    try {
      const r = await api.post('/api/dead-stock/run', { threshold_days: threshold }, { timeout: 60000 })
      addToast(`Detección registrada (#${r.data.run.id})`, 'success')
      loadRuns()
    } catch (err) {
      addToast(err.response?.data?.detail || 'No se pudo registrar la detección', 'error')
    } finally { setBusy(false) }
  }

  const items = analysis?.items || []
  const incidents = analysis?.incidents || []

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Capital inmovilizado</div>
          <div className="page-subtitle">
            Productos con stock sin ventas por el umbral elegido (antigüedad mínima de 90 días). Valor = stock × costo unitario.
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
          <label style={{ fontSize: 12, color: 'var(--text-secondary)' }}>Umbral de rotación</label>
          <div style={{ display: 'flex', gap: 4 }}>
            {THRESHOLDS.map(t => (
              <button key={t} className={`btn btn-sm ${threshold === t ? 'btn-primary' : 'btn-ghost'}`} onClick={() => pick(t)}>
                {t} días
              </button>
            ))}
          </div>
          <button className="btn btn-primary" onClick={register} disabled={busy || !analysis}>
            <Save size={14} /> {busy ? 'Registrando…' : 'Registrar detección'}
          </button>
        </div>
      </div>

      {!analysis && <div style={{ color: 'var(--text-muted)' }}>Cargando…</div>}

      {analysis && (
        <>
          <div className="stats-grid" style={{ marginBottom: 20 }}>
            <div className="stat-card">
              <div className="stat-label">Valor total inmovilizado</div>
              <div className="stat-value" style={{ color: 'var(--danger)' }}>{money(analysis.total_immobilized_value)}</div>
              <div className="stat-sub">{analysis.products_count} producto(s) sin rotación</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">% sobre el inventario</div>
              <div className="stat-value">
                {analysis.immobilized_percentage === null ? '—' : `${analysis.immobilized_percentage.toFixed(2)} %`}
              </div>
              <div className="stat-sub">Inventario valorizado: {money(analysis.inventory_total_value)}</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Máxima antigüedad sin rotación</div>
              <div className="stat-value">{analysis.max_days_without_rotation === null ? '—' : `${analysis.max_days_without_rotation} días`}</div>
              <div className="stat-sub">Umbral actual: {analysis.threshold_days} días</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Última detección registrada</div>
              {lastRun ? (
                <>
                  <div className="stat-value" style={{ fontSize: 18 }}>{fmtDateTime(lastRun.executed_at)}</div>
                  <div className="stat-sub">
                    <span className={`badge ${lastRun.trigger === 'manual' ? 'badge-info' : 'badge-accent'}`}>{TRIGGERS[lastRun.trigger]}</span>
                    {' '}umbral {lastRun.threshold_days} días · {money(lastRun.total_immobilized_value)}
                    {lastRun.user_name ? ` · ${lastRun.user_name}` : ''}
                  </div>
                </>
              ) : (
                <div className="stat-sub">{lastRun === undefined ? 'Cargando…' : 'Aún no se registró ninguna.'}</div>
              )}
            </div>
          </div>

          {incidents.length > 0 && (
            <div style={{ marginBottom: 16, padding: '8px 12px', borderRadius: 6, background: 'var(--warning-dim)', color: 'var(--warning)', fontSize: 13 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 600 }}>
                <AlertTriangle size={14} /> Incidencias ({incidents.length})
              </div>
              <div style={{ marginTop: 4 }}>
                {incidents.map(i => `${i.code ? i.code + ' ' : ''}${i.name}: ${i.message}`).join(' · ')}
              </div>
            </div>
          )}

          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            {items.length === 0 ? (
              <div className="empty-state"><Archive size={32} /><p>Ningún producto supera el umbral de {analysis.threshold_days} días sin rotación.</p></div>
            ) : (
              <div className="table-container">
                <table>
                  <thead>
                    <tr>
                      <th>Código</th><th>Producto</th><th style={{ textAlign: 'center' }}>ABC</th>
                      <th style={{ textAlign: 'right' }}>Días sin rotación</th>
                      <th>Última venta</th>
                      <th style={{ textAlign: 'right' }}>Stock</th>
                      <th style={{ textAlign: 'right' }}>Costo</th>
                      <th style={{ textAlign: 'right' }}>Valor inmovilizado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map(i => (
                      <tr key={i.product_id}>
                        <td><span className="mono" style={{ fontSize: 12 }}>{i.code || '—'}</span></td>
                        <td><Link to={`/company/kardex?product=${i.product_id}`} style={{ color: 'var(--accent)' }}>{i.name}</Link></td>
                        <td style={{ textAlign: 'center' }}>
                          {i.abc_category ? <span className={`badge ${ABC_BADGE[i.abc_category]}`}>{i.abc_category}</span> : <span style={{ color: 'var(--text-muted)' }}>—</span>}
                        </td>
                        <td style={{ textAlign: 'right' }} className="mono">{i.days_without_rotation}</td>
                        <td style={{ fontSize: 12 }}>{i.last_sale_date ? fmtDay(i.last_sale_date) : 'Sin ventas'}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{i.stock}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{money(i.unit_cost)}</td>
                        <td style={{ textAlign: 'right', fontWeight: 600 }} className="mono">{money(i.immobilized_value)}</td>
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
