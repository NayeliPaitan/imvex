import { Package2 } from 'lucide-react'

// Contenedor de las pantallas públicas de autenticación (recuperación de contraseña).
export default function AuthCard({ title, subtitle, children }) {
  return (
    <div style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg-base)',
      backgroundImage: 'radial-gradient(ellipse at 60% 10%, rgba(0,212,170,0.06) 0%, transparent 55%)',
    }}>
      <div style={{ width: '100%', maxWidth: 380, padding: '16px' }}>
        <div style={{ textAlign: 'center', marginBottom: 28 }}>
          <div style={{
            width: 48, height: 48, background: 'var(--accent-dim)', border: '1px solid var(--accent)',
            borderRadius: 12, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', marginBottom: 14,
          }}>
            <Package2 size={22} color="var(--accent)" />
          </div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: 'var(--text-primary)' }}>{title}</h1>
          {subtitle && <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 4 }}>{subtitle}</p>}
        </div>
        <div className="card" style={{ padding: '28px 24px' }}>{children}</div>
      </div>
    </div>
  )
}
