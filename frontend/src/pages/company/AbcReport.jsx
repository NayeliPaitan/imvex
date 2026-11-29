import { useEffect, useState } from 'react'
import { BarChart3, RefreshCw, FileSpreadsheet, FileText, AlertTriangle } from 'lucide-react'
import {
  ResponsiveContainer, ComposedChart, Bar, Line, XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine, Legend,
} from 'recharts'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'

const CAT_STYLE = {
  A: { label: 'Categoría A', color: 'var(--success)', badge: 'badge-success', hint: 'Hasta el 80 % acumulado' },
  B: { label: 'Categoría B', color: 'var(--warning)', badge: 'badge-warning', hint: 'Hasta el 95 % acumulado' },
  C: { label: 'Categoría C', color: 'var(--danger)', badge: 'badge-danger', hint: 'El resto' },
}

const fmtDateTime = (iso) =>
  iso ? new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'
const fmtDay = (iso) => iso ? new Date(iso + 'T12:00:00').toLocaleDateString('es-PE', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
const money = (n) => `S/ ${Number(n).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const TRIGGERS = { manual: 'Manual', scheduled: 'Automática' }

export default function AbcReport() {
  const [report, setReport] = useState(undefined) // undefined: cargando; null: sin ejecuciones
  const [runs, setRuns] = useState([])
  const [busy, setBusy] = useState(false)
  const { addToast } = useToast()

  const loadRuns = () => api.get('/api/abc/runs').then(r => setRuns(r.data)).catch(() => {})
  const loadLatest = () => api.get('/api/abc/latest')
    .then(r => setReport(r.data))
    .catch(err => { setReport(null); addToast(err.response?.data?.detail || 'Error al cargar la clasificación', 'error') })

  useEffect(() => { loadLatest(); loadRuns() }, [])

  const recalc = async () => {
    setBusy(true)
    try {
      const r = await api.post('/api/abc/run', null, { timeout: 60000 })
      setReport(r.data)
      loadRuns()
      addToast('Clasificación recalculada', 'success')
    } catch (err) {
      addToast(err.response?.data?.detail || 'No se pudo recalcular', 'error')
    } finally { setBusy(false) }
  }

  const openRun = async (id) => {
    try {
      const r = await api.get(`/api/abc/runs/${id}`)
      setReport(r.data)
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (err) {
      addToast(err.response?.data?.detail || 'No se pudo abrir la ejecución', 'error')
    }
  }

  const download = async (format) => {
    try {
      const r = await api.get(`/api/abc/runs/${report.run.id}/export`, { params: { format }, responseType: 'blob', timeout: 60000 })
      const url = URL.createObjectURL(r.data)
      const a = document.createElement('a')
      a.href = url
      a.download = `clasificacion_abc_${report.run.id}.${format}`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      addToast('No se pudo exportar el reporte', 'error')
    }
  }

  const items = report?.items || []
  const chartData = items.filter(i => !i.no_history).map(i => ({
    code: i.code || i.name, name: i.name, value: i.consumption_value, cumulative: i.cumulative_percentage,
  }))
  const noHistory = items.filter(i => i.no_history).length

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Clasificación ABC</div>
          <div className="page-subtitle">
            {report
              ? <>Ejecución #{report.run.id} · {fmtDateTime(report.run.executed_at)} · {TRIGGERS[report.run.trigger] || report.run.trigger}
                  {' '}· Ventana: {fmtDay(report.run.date_from)} al {fmtDay(report.run.date_to)} ({report.run.window_days} días)</>
              : 'Clasificación automática según el valor de consumo (unidades vendidas × costo)'}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {report && <button className="btn btn-ghost" onClick={() => download('xlsx')}><FileSpreadsheet size={14} /> Exportar Excel</button>}
          {report && <button className="btn btn-ghost" onClick={() => download('pdf')}><FileText size={14} /> Exportar PDF</button>}
          <button className="btn btn-primary" onClick={recalc} disabled={busy}>
            <RefreshCw size={14} /> {busy ? 'Calculando…' : 'Recalcular'}
          </button>
        </div>
      </div>

      {report === undefined && <div style={{ color: 'var(--text-muted)' }}>Cargando…</div>}

      {report === null && (
        <div className="card">
          <div className="empty-state">
            <BarChart3 size={32} />
            <p>Aún no hay clasificaciones. Pulsa «Recalcular» para generar la primera.</p>
          </div>
        </div>
      )}

      {report && (
        <>
          <div className="stats-grid" style={{ marginBottom: 20 }}>
            {['A', 'B', 'C'].map(c => (
              <div className="stat-card" key={c}>
                <div className="stat-label">{CAT_STYLE[c].label}</div>
                <div className="stat-value" style={{ color: CAT_STYLE[c].color }}>{report.summary[c].products}</div>
                <div className="stat-sub">
                  producto(s) · {report.summary[c].percentage.toFixed(1)} % del valor ({money(report.summary[c].value)})
                </div>
                <div className="stat-sub" style={{ fontSize: 11 }}>{CAT_STYLE[c].hint}</div>
              </div>
            ))}
            <div className="stat-card">
              <div className="stat-label">Exactitud de la clasificación</div>
              {report.accuracy.percentage === null ? (
                <>
                  <div className="stat-value" style={{ fontSize: 20 }}>Sin datos</div>
                  <div className="stat-sub">Ningún producto tiene clasificación manual</div>
                </>
              ) : (
                <>
                  <div className="stat-value">{report.accuracy.percentage.toFixed(2)} %</div>
                  <div className="stat-sub">{report.accuracy.matched} de {report.accuracy.evaluated} coinciden con la clasificación manual</div>
                </>
              )}
            </div>
          </div>

          {noHistory > 0 && (
            <div style={{ marginBottom: 16, padding: '8px 12px', borderRadius: 6, background: 'var(--warning-dim)', color: 'var(--warning)', fontSize: 13, display: 'flex', gap: 8, alignItems: 'center' }}>
              <AlertTriangle size={14} />
              {noHistory === items.length
                ? 'Ningún producto tiene ventas en la ventana: todos se clasificaron en C.'
                : `${noHistory} producto(s) sin ventas en la ventana: se clasificaron en C y conviene revisarlos.`}
            </div>
          )}

          <div className="card" style={{ marginBottom: 20 }}>
            <div style={{ fontWeight: 600, marginBottom: 12 }}>Curva de Pareto</div>
            {chartData.length === 0 ? (
              <div className="empty-state"><p>No hay productos con ventas para graficar.</p></div>
            ) : (
              <div style={{ width: '100%', height: 340 }}>
                <ResponsiveContainer>
                  <ComposedChart data={chartData} margin={{ top: 10, right: 20, bottom: 10, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="code" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} interval={0} angle={chartData.length > 8 ? -35 : 0}
                      textAnchor={chartData.length > 8 ? 'end' : 'middle'} height={chartData.length > 8 ? 60 : 30} />
                    <YAxis yAxisId="left" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }}
                      label={{ value: 'Valor de consumo (S/)', angle: -90, position: 'insideLeft', fill: 'var(--text-muted)', fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" domain={[0, 100]} tickFormatter={v => `${v}%`}
                      tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: 'var(--bg-surface)', border: '1px solid var(--border)', borderRadius: 6, fontSize: 12 }}
                      formatter={(v, n) => n === '% acumulado' ? [`${Number(v).toFixed(2)} %`, n] : [money(v), n]}
                      labelFormatter={(l, p) => p?.[0]?.payload?.name ? `${l} — ${p[0].payload.name}` : l} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <ReferenceLine yAxisId="right" y={80} stroke="var(--success)" strokeDasharray="5 4" label={{ value: '80 %', fill: 'var(--success)', fontSize: 11, position: 'insideTopRight' }} />
                    <ReferenceLine yAxisId="right" y={95} stroke="var(--warning)" strokeDasharray="5 4" label={{ value: '95 %', fill: 'var(--warning)', fontSize: 11, position: 'insideTopRight' }} />
                    <Bar yAxisId="left" dataKey="value" name="Valor de consumo" fill="var(--info)" radius={[3, 3, 0, 0]} />
                    <Line yAxisId="right" type="monotone" dataKey="cumulative" name="% acumulado" stroke="var(--accent)" strokeWidth={2} dot={{ r: 3 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="card" style={{ padding: 0, overflow: 'hidden', marginBottom: 20 }}>
            <div style={{ fontWeight: 600, padding: '16px 20px 0' }}>Detalle</div>
            {items.length === 0 ? (
              <div className="empty-state"><p>Esta ejecución no tiene productos.</p></div>
            ) : (
              <div className="table-container">
                <table>
                  <thead>
                    <tr>
                      <th>#</th><th>Código</th><th>Producto</th>
                      <th style={{ textAlign: 'right' }}>Unidades</th>
                      <th style={{ textAlign: 'right' }}>Costo</th>
                      <th style={{ textAlign: 'right' }}>Valor de consumo</th>
                      <th style={{ textAlign: 'right' }}>% indiv.</th>
                      <th style={{ textAlign: 'right' }}>% acum.</th>
                      <th style={{ textAlign: 'center' }}>ABC</th>
                      <th style={{ textAlign: 'center' }}>Manual</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map(i => (
                      <tr key={i.product_id}>
                        <td className="mono" style={{ fontSize: 12 }}>{i.position}</td>
                        <td><span className="mono" style={{ fontSize: 12 }}>{i.code || '—'}</span></td>
                        <td>
                          <div style={{ fontWeight: 500 }}>{i.name}</div>
                          {i.no_history && <div style={{ fontSize: 11, color: 'var(--warning)' }}>Sin historial: revisar</div>}
                        </td>
                        <td style={{ textAlign: 'right' }} className="mono">{i.units_sold}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{money(i.unit_cost)}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{money(i.consumption_value)}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{i.percentage.toFixed(2)}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{i.cumulative_percentage.toFixed(2)}</td>
                        <td style={{ textAlign: 'center' }}><span className={`badge ${CAT_STYLE[i.category].badge}`}>{i.category}</span></td>
                        <td style={{ textAlign: 'center' }}>
                          {i.manual_abc
                            ? <span className={`badge ${i.matches ? 'badge-success' : 'badge-danger'}`} title={i.matches ? 'Coincide' : 'No coincide'}>{i.manual_abc}{i.matches ? ' ✓' : ' ✗'}</span>
                            : <span style={{ color: 'var(--text-muted)' }}>—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ fontWeight: 600, padding: '16px 20px 0' }}>Historial de ejecuciones</div>
        {runs.length === 0 ? (
          <div className="empty-state"><p>Sin ejecuciones todavía.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Fecha</th><th>Tipo</th><th>Ventana</th>
                  <th style={{ textAlign: 'right' }}>Productos</th>
                  <th style={{ textAlign: 'right' }}>Valor total</th>
                  <th>Usuario</th><th></th>
                </tr>
              </thead>
              <tbody>
                {runs.map(r => (
                  <tr key={r.id} style={report?.run.id === r.id ? { background: 'var(--accent-dim)' } : undefined}>
                    <td className="mono">{r.id}</td>
                    <td style={{ fontSize: 12 }}>{fmtDateTime(r.executed_at)}</td>
                    <td><span className={`badge ${r.trigger === 'manual' ? 'badge-info' : 'badge-accent'}`}>{TRIGGERS[r.trigger] || r.trigger}</span></td>
                    <td style={{ fontSize: 12 }}>{fmtDay(r.date_from)} – {fmtDay(r.date_to)}</td>
                    <td style={{ textAlign: 'right' }} className="mono">{r.products_count}</td>
                    <td style={{ textAlign: 'right' }} className="mono">{money(r.total_consumption_value)}</td>
                    <td>{r.user_name || (r.trigger === 'scheduled' ? 'Sistema' : '—')}</td>
                    <td style={{ textAlign: 'right' }}>
                      <button className="btn btn-ghost btn-sm" onClick={() => openRun(r.id)} disabled={report?.run.id === r.id}>Ver</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  )
}
