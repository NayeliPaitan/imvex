import { useEffect, useRef, useState } from 'react'
import { Upload, Download, FileSpreadsheet, CheckCircle2, RotateCcw } from 'lucide-react'
import Layout from '../../components/Layout'
import api from '../../api'
import { useToast } from '../../hooks/useToast'

const fmtDate = (iso) =>
  iso ? new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'

export default function Import() {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const [batches, setBatches] = useState([])
  const [busy, setBusy] = useState(false)
  const inputRef = useRef(null)
  const { addToast } = useToast()

  const loadBatches = () => api.get('/api/imports/sales').then(r => setBatches(r.data)).catch(() => {})
  useEffect(() => { loadBatches() }, [])

  const downloadTemplate = async (format) => {
    try {
      const r = await api.get('/api/imports/sales/template', { params: { format }, responseType: 'blob' })
      const url = URL.createObjectURL(r.data)
      const a = document.createElement('a')
      a.href = url
      a.download = `plantilla_historial_ventas.${format}`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      addToast('No se pudo descargar la plantilla', 'error')
    }
  }

  const upload = (url) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.post(url, fd, { timeout: 120000 })
  }

  const reset = () => {
    setFile(null); setPreview(null); setResult(null)
    if (inputRef.current) inputRef.current.value = ''
  }

  const onPick = async (e) => {
    const f = e.target.files?.[0]
    setPreview(null); setResult(null)
    setFile(f || null)
    if (!f) return
    setBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', f)
      const r = await api.post('/api/imports/sales/preview', fd, { timeout: 120000 })
      setPreview(r.data)
    } catch (err) {
      addToast(err.response?.data?.detail || 'No se pudo leer el archivo', 'error')
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
    } finally { setBusy(false) }
  }

  const confirmImport = async () => {
    setBusy(true)
    try {
      const r = await upload('/api/imports/sales')
      setResult(r.data)
      setPreview(null)
      addToast('Historial importado', 'success')
      loadBatches()
    } catch (err) {
      addToast(err.response?.data?.detail || 'Error al importar', 'error')
    } finally { setBusy(false) }
  }

  const revert = async (b) => {
    if (!confirm(`¿Revertir el lote "${b.filename}"? Se eliminarán las ${b.sales_count} venta(s) importadas en ese lote. Las demás ventas no se tocan.`)) return
    try {
      await api.delete(`/api/imports/sales/${b.id}`)
      addToast('Lote revertido', 'success')
      loadBatches()
    } catch (err) {
      addToast(err.response?.data?.detail || 'Error al revertir', 'error')
    }
  }

  const th = { textAlign: 'left' }

  return (
    <Layout theme="theme-company">
      <div className="page-header">
        <div>
          <div className="page-title">Importar historial</div>
          <div className="page-subtitle">Carga el historial de ventas desde un archivo Excel o CSV</div>
        </div>
      </div>

      {/* Paso 1: plantilla */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ fontWeight: 600, marginBottom: 6 }}>1. Descarga la plantilla</div>
        <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 12 }}>
          Columnas: <span className="mono">fecha</span> (dd/mm/aaaa o aaaa-mm-dd), <span className="mono">codigo</span> del producto,
          {' '}<span className="mono">cantidad</span> (entero), <span className="mono">precio_unitario</span> (opcional) y
          {' '}<span className="mono">documento</span> (opcional). Máximo 5 MB y 20 000 filas. Las filas con el mismo documento y fecha forman una sola venta.
          Importar historial no modifica el stock.
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button className="btn btn-ghost" onClick={() => downloadTemplate('xlsx')}><Download size={14} /> Plantilla Excel (.xlsx)</button>
          <button className="btn btn-ghost" onClick={() => downloadTemplate('csv')}><Download size={14} /> Plantilla CSV</button>
        </div>
      </div>

      {/* Paso 2: archivo */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ fontWeight: 600, marginBottom: 12 }}>2. Elige el archivo</div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            ref={inputRef} type="file" accept=".csv,.xlsx"
            onChange={onPick} disabled={busy} className="form-input" style={{ maxWidth: 360 }}
          />
          {(file || result) && <button className="btn btn-ghost" onClick={reset} disabled={busy}>Limpiar</button>}
          {busy && <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Procesando…</span>}
        </div>
      </div>

      {/* Paso 3: vista previa */}
      {preview && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div style={{ fontWeight: 600, marginBottom: 12 }}>3. Vista previa</div>
          <div className="stats-grid" style={{ marginBottom: 16 }}>
            <div className="stat-card"><div className="stat-label">Filas leídas</div><div className="stat-value">{preview.rows_total}</div></div>
            <div className="stat-card"><div className="stat-label">Filas válidas</div><div className="stat-value" style={{ color: 'var(--success)' }}>{preview.rows_valid}</div></div>
            <div className="stat-card"><div className="stat-label">Filas rechazadas</div><div className="stat-value" style={{ color: preview.rows_rejected ? 'var(--danger)' : undefined }}>{preview.rows_rejected}</div></div>
            <div className="stat-card"><div className="stat-label">Ventas a crear</div><div className="stat-value">{preview.sales_count}</div></div>
          </div>

          {preview.already_imported && (
            <div style={{ marginBottom: 12, padding: '8px 12px', borderRadius: 6, background: 'var(--warning-dim)', color: 'var(--warning)', fontSize: 13 }}>
              Este archivo ya fue importado. Revierte el lote anterior para volver a cargarlo.
            </div>
          )}

          {preview.rejected.length > 0 && (
            <>
              <div style={{ fontWeight: 600, fontSize: 13, margin: '8px 0' }}>Filas rechazadas (no se importarán)</div>
              <div className="table-container" style={{ maxHeight: 260, overflowY: 'auto', marginBottom: 16 }}>
                <table>
                  <thead><tr><th style={th}>Fila</th><th style={th}>Motivo</th></tr></thead>
                  <tbody>
                    {preview.rejected.map(r => (
                      <tr key={r.row}><td className="mono">{r.row}</td><td style={{ color: 'var(--danger)' }}>{r.reason}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {preview.valid_preview.length > 0 && (
            <>
              <div style={{ fontWeight: 600, fontSize: 13, margin: '8px 0' }}>
                Primeras filas válidas ({preview.valid_preview.length} de {preview.rows_valid})
              </div>
              <div className="table-container" style={{ marginBottom: 16 }}>
                <table>
                  <thead>
                    <tr>
                      <th style={th}>Fila</th><th style={th}>Fecha</th><th style={th}>Código</th><th style={th}>Producto</th>
                      <th style={{ textAlign: 'right' }}>Cantidad</th><th style={{ textAlign: 'right' }}>Precio</th><th style={th}>Documento</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.valid_preview.map(v => (
                      <tr key={v.row}>
                        <td className="mono">{v.row}</td>
                        <td>{v.fecha}</td>
                        <td className="mono">{v.codigo}</td>
                        <td>{v.producto}</td>
                        <td style={{ textAlign: 'right' }} className="mono">{v.cantidad}</td>
                        <td style={{ textAlign: 'right' }} className="mono">S/ {v.precio_unitario.toFixed(2)}</td>
                        <td>{v.documento || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <div style={{ display: 'flex', gap: 8 }}>
            <button
              className="btn btn-primary" onClick={confirmImport}
              disabled={busy || preview.rows_valid === 0 || preview.already_imported}
            >
              <Upload size={14} /> Confirmar importación de {preview.rows_valid} fila(s)
            </button>
            <button className="btn btn-ghost" onClick={reset} disabled={busy}>Cancelar</button>
          </div>
        </div>
      )}

      {/* Resultado */}
      {result && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, marginBottom: 8 }}>
            <CheckCircle2 size={16} color="var(--success)" /> Importación completada
          </div>
          <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            {result.rows_imported} de {result.rows_total} fila(s) importadas en {result.sales_count} venta(s)
            {result.rows_rejected > 0 && <> · {result.rows_rejected} rechazada(s)</>}.
          </div>
          {result.rejected?.length > 0 && (
            <div className="table-container" style={{ maxHeight: 200, overflowY: 'auto', marginTop: 12 }}>
              <table>
                <thead><tr><th style={th}>Fila</th><th style={th}>Motivo</th></tr></thead>
                <tbody>
                  {result.rejected.map(r => <tr key={r.row}><td className="mono">{r.row}</td><td>{r.reason}</td></tr>)}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Historial de lotes */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ padding: '16px 18px', borderBottom: '1px solid var(--border)', fontWeight: 600, fontSize: 13 }}>
          Lotes importados
        </div>
        {batches.length === 0 ? (
          <div className="empty-state"><FileSpreadsheet size={32} /><p>Aún no hay importaciones.</p></div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th style={th}>Fecha</th><th style={th}>Archivo</th><th style={th}>Usuario</th>
                  <th style={{ textAlign: 'right' }}>Importadas</th><th style={{ textAlign: 'right' }}>Rechazadas</th>
                  <th style={{ textAlign: 'right' }}>Ventas</th><th style={th}>Estado</th><th></th>
                </tr>
              </thead>
              <tbody>
                {batches.map(b => (
                  <tr key={b.id}>
                    <td style={{ fontSize: 12 }}>{fmtDate(b.created_at)}</td>
                    <td>{b.filename}</td>
                    <td>{b.user_name || '—'}</td>
                    <td style={{ textAlign: 'right' }} className="mono">{b.rows_imported}/{b.rows_total}</td>
                    <td style={{ textAlign: 'right' }} className="mono">{b.rows_rejected}</td>
                    <td style={{ textAlign: 'right' }} className="mono">{b.status === 'reverted' ? '—' : b.sales_count}</td>
                    <td>
                      <span className={`badge ${b.status === 'completed' ? 'badge-success' : 'badge-warning'}`}>
                        {b.status === 'completed' ? 'Importado' : 'Revertido'}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      {b.status === 'completed' && (
                        <button className="btn btn-danger btn-sm" onClick={() => revert(b)}><RotateCcw size={12} /> Revertir</button>
                      )}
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
