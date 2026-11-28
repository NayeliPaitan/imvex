import { useSyncExternalStore } from 'react'

// Almacén global de avisos: cualquier componente puede llamar a addToast (incluido el modal de
// perfil) y un único <ToastHost /> montado en main.jsx los muestra.
let toasts = []
const listeners = new Set()

const emit = () => listeners.forEach(l => l())
const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l) }
const getSnapshot = () => toasts

function addToast(message, type = 'info') {
  const id = `${Date.now()}-${Math.random()}`
  toasts = [...toasts, { id, message, type }]
  emit()
  setTimeout(() => { toasts = toasts.filter(t => t.id !== id); emit() }, 3500)
}

export function ToastHost() {
  const items = useSyncExternalStore(subscribe, getSnapshot)
  return (
    <div className="toast-container">
      {items.map(t => (
        <div key={t.id} className={`toast toast-${t.type}`}>{t.message}</div>
      ))}
    </div>
  )
}

export function useToast() {
  return { addToast }
}
