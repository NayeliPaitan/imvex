import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, CartesianGrid, Legend, LineChart, Line,
} from 'recharts'
import {
  Package, AlertTriangle, DollarSign, TrendingUp, ShoppingCart, Repeat, Target, Archive, PackageX, PackageCheck,
} from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useAuth } from '../../contexts/AuthContext'
import { recentMonths, shortMonthLabel } from '../../utils/months'

const fmt = (v) => `S/ ${Number(v).toLocaleString('es-PE', { minimumFractionDigits: 2 })}`
const num = (v) => Number(v).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

// Los cuatro indicadores de la Tabla 3
const INDICATORS = [
  { key: 'rotation', title: 'Rotación de inventario', icon: Repeat, color: 'var(--info)',
    show: (i) => `${num(i.value)} veces`, detail: (i) => `Costo de ventas S/ ${num(i.numerator)} ÷ inventario promedio S/ ${num(i.denominator)}` },
  { key: 'abc_accuracy', title: 'Exactitud de la clasificación ABC', icon: Target, color: 'var(--success)',
    show: (i) => `${num(i.value)} %`, detail: (i) => `${i.numerator} de ${i.denominator} productos con clasificación manual coinciden` },
  { key: 'immobilized', title: 'Capital inmovilizado', icon: Archive, color: 'var(--warning)',
    show: (i) => `${num(i.value)} %`, detail: (i) => `S/ ${num(i.numerator)} de S/ ${num(i.denominator)} (umbral de ${i.threshold_days} días)` },
  { key: 'stockouts', title: 'Quiebres de stock', icon: PackageX, color: 'var(--danger)',
    show: (i) => `${num(i.value)} %`, detail: (i) => `${i.numerator} quiebre(s) ÷ ${i.denominator} pedido(s) del mes` },
]

const CAT = {
  A: { color: 'var(--success)', badge: 'badge-success', hint: 'Alto valor' },
  B: { color: 'var(--warning)', badge: 'badge-warning', hint: 'Valor medio' },
  C: { color: 'var(--danger)', badge: 'badge-danger', hint: 'Bajo valor' },
}

function IndicatorCard({ meta, ind }) {
  const noData = !ind || ind.value === null || ind.value === undefined
  return (
    <div className="stat-card" title={ind?.formula} data-indicator={meta.key}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
        <div style={{ width: 34, height: 34, borderRadius: 8, background: `${meta.color}18`, flexShrink: 0,
          display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <meta.icon size={16} color={meta.color} />
        </div>
        <span className="stat-label" style={{ marginBottom: 0 }}>{meta.title}</span>
      </div>
      {noData ? (
        <div className="stat-value" style={{ fontSize: 20, color: 'var(--text-muted)' }}>Sin datos</div>
      ) : (
        <div className="stat-value" style={{ fontSize: 26 }}>{meta.show(ind)}</div>
      )}
      <div className="stat-sub" style={{ marginTop: 8 }}>{noData && ind ? 'No hay datos suficientes para calcularlo' : (ind ? meta.detail(ind) : '')}</div>
      {ind && <div className="stat-sub" style={{ fontSize: 10, marginTop: 6, lineHeight: 1.35 }}>{ind.formula}</div>}
    </div>
  )
}

export default function CompanyDashboard() {
  const { user } = useAuth()
  const months = useMemo(() => recentMonths(24), [])
  const [month, setMonth] = useState(months[0].value)
  const [stats, setStats] = useState(null)
  const [data, setData] = useState(null)       // indicadores del mes
  const [history, setHistory] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadingMonth, setLoadingMonth] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/api/inventory/dashboard').then(r => setStats(r.data)).catch(() => {}).finally(() => setLoading(false))
    api.get('/api/dashboard/indicators/history', { params: { months: 6 } }).then(r => setHistory(r.data)).catch(() => setHistory([]))
  }, [])

  useEffect(() => {
    let alive = true
    setLoadingMonth(true)
    setError('')
    api.get('/api/dashboard/indicators', { params: { month } })
      .then(r => { if (alive) setData(r.data) })
      .catch(err => { if (alive) setError(err.response?.data?.detail || 'No se pudieron cargar los indicadores') })
      .finally(() => { if (alive) setLoadingMonth(false) })
    return () => { alive = false }
  }, [month])

  if (loading) return (
    <Layout theme="theme-company">
      <div style={{ color: 'var(--text-muted)', padding: 40 }}>Cargando dashboard...</div>
    </Layout>
  )

  const CARDS = [
    { label: 'Productos activos', value: stats?.total_products ?? 0, icon: Package, color: 'var(--accent)' },
    { label: 'Stock bajo / agotado', value: stats?.low_stock_count ?? 0, icon: AlertTriangle, color: 'var(--warning)' },
    { label: 'Ventas hoy', value: fmt(stats?.total_sales_today ?? 0), icon: DollarSign, color: 'var(--success)', mono: true },
    { label: 'Ventas este mes', value: fmt(stats?.total_sales_month ?? 0), icon: TrendingUp, color: 'var(--info)', mono: true },
  ]

  const dist = data?.abc_distribution
  const alerts = data?.reorder_alerts || []
  const chartData = (history || []).map(h => ({
    month: shortMonthLabel(h.month),
    rotation: h.indicators.rotation.value,
    abc_accuracy: h.indicators.abc_accuracy.value,
    immobilized: h.indicators.immobilized.value,
    stockouts: h.indicators.stockouts.value,
  }))
  const chartHasData = chartData.some(d => ['rotation', 'abc_accuracy', 'immobilized', 'stockouts'].some(k => d[k] !== null && d[k] !== undefined))
  const tip = { background: 'var(--bg-elevated)', border: '1px solid var(--border)', borderRadius: 6, fontSize: 12 }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Dashboard</div>
          <div className="page-subtitle">Bienvenido, {user?.full_name || user?.username}</div>
        </div>
        <div className="form-group" style={{ minWidth: 180 }}>
          <label className="form-label" htmlFor="month-select">Mes de los indicadores</label>
          <select id="month-select" className="form-input" value={month} onChange={e => setMonth(e.target.value)}>
            {months.map(m => <option key={m.value} value={m.value}>{m.label}</option>)}
          </select>
        </div>
      </div>

      {/* Indicadores de la Tabla 3 */}
      {error && <div className="card" style={{ marginBottom: 16, color: 'var(--danger)' }}>{error}</div>}
      <div className="indicator-grid" style={{ marginBottom: 8, opacity: loadingMonth ? 0.6 : 1 }}>
        {INDICATORS.map(meta => <IndicatorCard key={meta.key} meta={meta} ind={data?.indicators?.[meta.key]} />)}
      </div>
      {data && (
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 20 }}>
          Periodo: {data.period.from.split('-').reverse().join('/')} al {data.period.to.split('-').reverse().join('/')}.
          {' '}La exactitud ABC y el capital inmovilizado reflejan el estado actual (última clasificación y análisis en vivo).
        </div>
      )}

      <div className="dashboard-panels" style={{ marginBottom: 24 }}>
        {/* Distribución ABC */}
        <div className="card">
          <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 16, color: 'var(--text-secondary)' }}>
            DISTRIBUCIÓN ABC
          </h3>
          {dist?.categories?.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {dist.categories.map(c => (
                <div key={c.category}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 5 }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className={`badge ${CAT[c.category].badge}`}>Categoría {c.category}</span>
                      <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{c.products} producto(s)</span>
                    </span>
                    <span className="mono" style={{ fontSize: 13, fontWeight: 600 }}>{num(c.percentage)} % del valor</span>
                  </div>
                  <div style={{ height: 8, borderRadius: 4, background: 'var(--bg-elevated)', overflow: 'hidden' }}>
                    <div style={{ width: `${Math.min(c.percentage, 100)}%`, height: '100%', background: CAT[c.category].color }} />
                  </div>
                </div>
              ))}
              <Link to="/company/abc" style={{ fontSize: 12, color: 'var(--accent)', textDecoration: 'none' }}>Ver la clasificación completa</Link>
            </div>
          ) : (
            <div className="empty-state" style={{ padding: '24px 0' }}>
              <Target size={28} />
              <p style={{ marginTop: 8, fontSize: 13 }}>Aún no hay una clasificación ABC.</p>
              <Link to="/company/abc" style={{ fontSize: 12, color: 'var(--accent)' }}>Ejecutar la clasificación</Link>
            </div>
          )}
        </div>

        {/* Alertas de reposición */}
        <div className="card">
          <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 16, color: 'var(--text-secondary)' }}>
            ALERTAS DE REPOSICIÓN {alerts.length > 0 && <span className="badge badge-danger" style={{ marginLeft: 6 }}>{alerts.length}</span>}
          </h3>
          {alerts.length > 0 ? (
            <div className="table-container" style={{ maxHeight: 260, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr><th>Producto</th><th style={{ textAlign: 'right' }}>Stock</th><th style={{ textAlign: 'right' }}>ROP</th><th>Proveedor</th><th style={{ textAlign: 'right' }}>Entrega</th></tr>
                </thead>
                <tbody>
                  {alerts.map(a => (
                    <tr key={a.product_id}>
                      <td>{a.name}{a.code && <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{a.code}</div>}</td>
                      <td className="mono" style={{ textAlign: 'right', color: a.stock === 0 ? 'var(--danger)' : 'var(--warning)' }}>{a.stock}</td>
                      <td className="mono" style={{ textAlign: 'right' }}>{num(a.reorder_point)}</td>
                      <td>{a.supplier_name || '—'}</td>
                      <td className="mono" style={{ textAlign: 'right' }}>{a.lead_time_days ? `${a.lead_time_days} d` : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state" style={{ padding: '24px 0' }}>
              <PackageCheck size={28} />
              <p style={{ marginTop: 8, fontSize: 13 }}>Ningún producto necesita reposición</p>
            </div>
          )}
        </div>
      </div>

      {/* KPI de ventas existentes */}
      <div className="stats-grid" style={{ marginBottom: 24 }}>
        {CARDS.map(c => (
          <div key={c.label} className="stat-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
              <div style={{
                width: 34, height: 34, borderRadius: 8,
                background: `${c.color}18`, display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                <c.icon size={16} color={c.color} />
              </div>
              <span className="stat-label" style={{ marginBottom: 0 }}>{c.label}</span>
            </div>
            <div className={`stat-value ${c.mono ? 'mono' : ''}`} style={{ fontSize: c.mono ? 20 : 28 }}>
              {c.value}
            </div>
          </div>
        ))}
      </div>

      {/* Evolución de los indicadores en 6 meses */}
      <div className="card" style={{ marginBottom: 24 }}>
        <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 4, color: 'var(--text-secondary)' }}>
          EVOLUCIÓN DE LOS INDICADORES — ÚLTIMOS 6 MESES
        </h3>
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 12 }}>
          Rotación (veces, eje derecho) y porcentajes (eje izquierdo). Los meses sin datos quedan sin punto. La exactitud ABC y
          el capital inmovilizado se calculan con el estado actual, por eso son iguales en todos los meses.
        </div>
        {chartHasData ? (
          <div style={{ minWidth: 0 }}>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={chartData} margin={{ left: 0, right: 8, top: 8 }}>
                <CartesianGrid stroke="var(--border-subtle)" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis yAxisId="pct" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} width={36} unit="%" />
                <YAxis yAxisId="rot" orientation="right" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} width={36} />
                <Tooltip contentStyle={tip} labelStyle={{ color: 'var(--text-primary)' }}
                  formatter={(v, name) => (v === null || v === undefined ? ['Sin datos', name] : [name === 'Rotación (veces)' ? num(v) : `${num(v)} %`, name])} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line yAxisId="rot" type="monotone" dataKey="rotation" name="Rotación (veces)" stroke="var(--info)" strokeWidth={2} dot={{ r: 3 }} />
                <Line yAxisId="pct" type="monotone" dataKey="abc_accuracy" name="Exactitud ABC" stroke="var(--success)" strokeWidth={2} dot={{ r: 3 }} />
                <Line yAxisId="pct" type="monotone" dataKey="immobilized" name="Capital inmovilizado" stroke="var(--warning)" strokeWidth={2} dot={{ r: 3 }} />
                <Line yAxisId="pct" type="monotone" dataKey="stockouts" name="Quiebres de stock" stroke="var(--danger)" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="empty-state" style={{ padding: '24px 0' }}>
            <TrendingUp size={28} />
            <p style={{ marginTop: 8, fontSize: 13 }}>{history === null ? 'Cargando…' : 'Sin datos en los últimos 6 meses'}</p>
          </div>
        )}
      </div>

      <div className="dashboard-panels">
        {/* Top Products Chart */}
        <div className="card">
          <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 16, color: 'var(--text-secondary)' }}>
            TOP PRODUCTOS — ESTE MES
          </h3>
          {stats?.top_products?.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={stats.top_products} layout="vertical" margin={{ left: 0, right: 20 }}>
                <XAxis type="number" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="name" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} width={110} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={tip}
                  formatter={(v) => [v, 'unidades']}
                  labelStyle={{ color: 'var(--text-primary)' }}
                />
                <Bar dataKey="qty" radius={[0, 4, 4, 0]}>
                  {stats.top_products.map((_, i) => (
                    <Cell key={i} fill={i === 0 ? 'var(--accent)' : 'var(--info)'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty-state" style={{ padding: '24px 0' }}>
              <ShoppingCart size={28} />
              <p style={{ marginTop: 8, fontSize: 13 }}>Sin ventas este mes</p>
            </div>
          )}
        </div>

        {/* Recent Sales */}
        <div className="card">
          <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 16, color: 'var(--text-secondary)' }}>
            VENTAS RECIENTES
          </h3>
          {stats?.recent_sales?.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {stats.recent_sales.map(s => (
                <div key={s.id} style={{
                  display: 'flex', alignItems: 'center', gap: 12,
                  padding: '10px 12px', background: 'var(--bg-elevated)',
                  borderRadius: 6, border: '1px solid var(--border)',
                }}>
                  <div style={{
                    width: 28, height: 28, borderRadius: 6, background: 'var(--success-dim)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
                  }}>
                    <ShoppingCart size={12} color="var(--success)" />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 12, fontWeight: 600 }}>Venta #{s.id}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {new Date(s.date).toLocaleString('es-PE', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })}
                    </div>
                  </div>
                  <span className="mono" style={{ fontSize: 13, fontWeight: 600, color: 'var(--success)' }}>
                    {fmt(s.total)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state" style={{ padding: '24px 0' }}>
              <ShoppingCart size={28} />
              <p style={{ marginTop: 8, fontSize: 13 }}>Sin ventas registradas</p>
            </div>
          )}
        </div>
      </div>
    </Layout>
  )
}
