// Meses para los selectores (el servidor usa la hora de Lima; aquí se usa la fecha local del navegador).
const MONTH_NAMES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

export const monthValue = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`

export function monthLabel(value) {
  const [y, m] = value.split('-').map(Number)
  const name = MONTH_NAMES[m - 1]
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${y}`
}

export function shortMonthLabel(value) {
  const [y, m] = value.split('-').map(Number)
  return `${MONTH_NAMES[m - 1].slice(0, 3)} ${String(y).slice(2)}`
}

// Los últimos n meses, el mes en curso primero.
export function recentMonths(n = 24) {
  const now = new Date()
  return Array.from({ length: n }, (_, i) => {
    const value = monthValue(new Date(now.getFullYear(), now.getMonth() - i, 1))
    return { value, label: monthLabel(value) }
  })
}

export const todayISO = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export const monthStartISO = () => `${monthValue(new Date())}-01`

// Descarga un blob con el nombre de Content-Disposition (o el indicado si no viene).
export function saveBlob(response, fallbackName) {
  const cd = response.headers?.['content-disposition'] || ''
  const m = /filename="?([^";]+)"?/.exec(cd)
  const url = URL.createObjectURL(response.data)
  const a = document.createElement('a')
  a.href = url
  a.download = m ? m[1] : fallbackName
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
