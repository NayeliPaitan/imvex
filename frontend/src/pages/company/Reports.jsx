import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileSpreadsheet, FileText, PackageCheck, Boxes, Archive, Gauge, ArrowLeftRight, BarChart3 } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'
import { monthStartISO, recentMonths, saveBlob, todayISO } from '../../utils/months'

const MAX_DAYS = 366

function ReportCard({ icon: Icon, title, description, filters, validate, report, params }) {
  const [busy, setBusy] = useState('')
  const { addToast } = useToast()

  const download = async (format) => {
    const problem = validate?.()
    if (problem) { addToast(problem, 'error'); return }
    setBusy(format)
    try {
      const r = await api.get(`/api/reports/${report}`, {
        params: { format, ...(params || {}) }, responseType: 'blob', timeout: 120000,
      })
      saveBlob(r, `reporte_${report}.${format}`)
    } catch (err) {
      let msg = 'No se pudo generar el reporte'
      try {   // con responseType blob el detalle del error llega como Blob
        const body = JSON.parse(await err.response.data.text())
        if (typeof body.detail === 'string') msg = body.detail
      } catch { /* se usa el mensaje genérico */ }
      addToast(msg, 'error')
    } finally { setBusy('') }
  }

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }} data-report={report}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <div style={{ width: 34, height: 34, borderRadius: 8, background: 'var(--accent-dim)', flexShrink: 0,
          display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Icon size={16} color="var(--accent)" />
        </div>
        <div style={{ fontSize: 15, fontWeight: 600 }}>{title}</div>
      </div>
      <p style={{ fontSize: 12, color: 'var(--text-secondary)', flex: 1 }}>{description}</p>
      {filters}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button className="btn btn-ghost" onClick={() => download('xlsx')} disabled={!!busy}>
          <FileSpreadsheet size={14} /> {busy === 'xlsx' ? 'Generando…' : 'Excel'}
        </button>
        <button className="btn btn-ghost" onClick={() => download('pdf')} disabled={!!busy}>
          <FileText size={14} /> {busy === 'pdf' ? 'Generando…' : 'PDF'}
        </button>
      </div>
    </div>
  )
}

export default function Reports() {
  const months = useMemo(() => recentMonths(24), [])
  const [threshold, setThreshold] = useState('')
  const [month, setMonth] = useState(months[0].value)
  const [from, setFrom] = useState(monthStartISO())
  const [to, setTo] = useState(todayISO())

  const validateRange = () => {
    if (!from || !to) return 'Indica las fechas desde y hasta'
    if (to < from) return 'La fecha final no puede ser anterior a la inicial'
    const days = Math.round((new Date(`${to}T00:00:00`) - new Date(`${from}T00:00:00`)) / 86400000) + 1
    if (days > MAX_DAYS) return `El rango no puede superar ${MAX_DAYS} días`
    return ''
  }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Reportes</div>
          <div className="page-subtitle">Descarga la información de tu empresa en Excel o PDF</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 300px), 1fr))', gap: 16 }}>
        <ReportCard report="inventory" icon={Boxes} title="Inventario valorizado"
          description="Productos activos con código, categoría, proveedor, stock, costo, valor, clasificación ABC, stock de seguridad, punto de reorden, estado y totales." />

        <ReportCard report="reorder" icon={PackageCheck} title="Productos por reponer"
          description="Productos con stock igual o menor al punto de reorden: stock, faltante (ROP − stock), proveedor y tiempo de entrega." />

        <ReportCard report="dead-stock" icon={Archive} title="Capital inmovilizado"
          description="Productos sin rotación y el valor detenido, según el umbral elegido."
          params={threshold ? { threshold } : {}}
          filters={(
            <div className="form-group">
              <label className="form-label" htmlFor="rep-threshold">Umbral de rotación</label>
              <select id="rep-threshold" className="form-input" value={threshold} onChange={e => setThreshold(e.target.value)}>
                <option value="">El de la empresa</option>
                <option value="90">90 días</option>
                <option value="180">180 días</option>
                <option value="365">365 días</option>
              </select>
            </div>
          )} />

        <ReportCard report="indicators" icon={Gauge} title="Indicadores del mes"
          description="Rotación, exactitud ABC, capital inmovilizado y quiebres de stock, con sus numeradores, denominadores y fórmulas."
          params={{ month }}
          filters={(
            <div className="form-group">
              <label className="form-label" htmlFor="rep-month">Mes</label>
              <select id="rep-month" className="form-input" value={month} onChange={e => setMonth(e.target.value)}>
                {months.map(m => <option key={m.value} value={m.value}>{m.label}</option>)}
              </select>
            </div>
          )} />

        <ReportCard report="movements" icon={ArrowLeftRight} title="Movimientos de inventario"
          description={`Entradas, salidas y ajustes del periodo (máximo ${MAX_DAYS} días).`}
          params={{ date_from: from, date_to: to }} validate={validateRange}
          filters={(
            <div className="grid-2" style={{ gap: 10 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="rep-from">Desde</label>
                <input id="rep-from" className="form-input" type="date" value={from} max={to || undefined} onChange={e => setFrom(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="rep-to">Hasta</label>
                <input id="rep-to" className="form-input" type="date" value={to} min={from || undefined} onChange={e => setTo(e.target.value)} />
              </div>
            </div>
          )} />

        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ width: 34, height: 34, borderRadius: 8, background: 'var(--accent-dim)', flexShrink: 0,
              display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <BarChart3 size={16} color="var(--accent)" />
            </div>
            <div style={{ fontSize: 15, fontWeight: 600 }}>Clasificación ABC</div>
          </div>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)', flex: 1 }}>
            El reporte de cada ejecución de la clasificación ABC se descarga desde su propia pantalla.
          </p>
          <div>
            <Link to="/company/abc" className="btn btn-ghost">Ir a Clasificación ABC</Link>
          </div>
        </div>
      </div>
    </Layout>
  )
}
