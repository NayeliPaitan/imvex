import { useState, useRef, useEffect } from 'react'
import { NavLink, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import {
  LayoutDashboard, Building2, Package, ShoppingCart,
  Boxes, Tags, LogOut, X, Camera, KeyRound, Save,
  Link as LinkIcon, Upload, UserCog, FileUp,
  Sun, Moon, Truck, BookOpen, BarChart3, PackageCheck, Bell, Archive, FileText, Menu,
} from 'lucide-react'
import api from '../api'
import { useToast } from '../hooks/useToast'

const ROLE_LABELS = {
  superadmin:    'Saas Imvex',
  company_admin: 'Administrador',
  company_user:  'Cajero',
  inventory_manager: 'Encargado de inventario',
}

// Solo rutas que existen. Los módulos de la Tesis se agregan al menú cuando tengan página.
const ADMIN_NAV = [
  { section: 'SaaS Core' },
  { to: '/admin',               label: 'Dashboard',             icon: LayoutDashboard, end: true },
  { to: '/admin/companies',     label: 'Empresas / Clientes',   icon: Building2 },
]

const COMPANY_NAV = [
  { section: 'Operaciones' },
  { to: '/company',            label: 'Dashboard',   icon: LayoutDashboard, end: true },

  { section: 'Catálogo' },
  { to: '/company/products',   label: 'Productos',   icon: Package },
  { to: '/company/categories', label: 'Categorías',  icon: Tags },
  { to: '/company/suppliers',  label: 'Proveedores', icon: Truck },

  { section: 'Movimientos' },
  { to: '/company/sales',       label: 'Ventas',      icon: ShoppingCart },
  { to: '/company/inventory',   label: 'Inventario',  icon: Boxes },
  { to: '/company/kardex',      label: 'Kardex',      icon: BookOpen },
  { to: '/company/import',      label: 'Importar historial', icon: FileUp },

  { section: 'Análisis' },
  { to: '/company/abc',         label: 'Clasificación ABC', icon: BarChart3 },
  { to: '/company/parameters',  label: 'Stock y reorden', icon: PackageCheck },
  { to: '/company/alerts',      label: 'Alertas',         icon: Bell },
  { to: '/company/dead-stock',  label: 'Capital inmovilizado', icon: Archive },
  { to: '/company/reports',     label: 'Reportes',        icon: FileText },

  { section: 'Administración' },
  { to: '/company/users',      label: 'Usuarios',    icon: UserCog },
]

// Menú del Encargado de inventario: productos, categorías, proveedores (lectura), inventario y kardex
const INVENTORY_MANAGER_NAV = [
  { section: 'Inventario' },
  { to: '/company/inventory',  label: 'Inventario',  icon: Boxes },
  { to: '/company/products',   label: 'Productos',   icon: Package },
  { to: '/company/categories', label: 'Categorías',  icon: Tags },
  { to: '/company/suppliers',  label: 'Proveedores', icon: Truck },
  { to: '/company/kardex',     label: 'Kardex',      icon: BookOpen },
  { to: '/company/parameters', label: 'Stock y reorden', icon: PackageCheck },
  { to: '/company/alerts',     label: 'Alertas',     icon: Bell },
]

// ─── Avatar ───────────────────────────────────────────────────────────────────
function Avatar({ user, size = 34, onClick }) {
  const [err, setErr] = useState(false)
  const initial = (user?.full_name || user?.username || '?')[0].toUpperCase()
  const base = {
    width: size, height: size, borderRadius: '50%', flexShrink: 0,
    border: '2px solid var(--accent)', overflow: 'hidden',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    cursor: onClick ? 'pointer' : 'default', transition: 'opacity 0.15s',
  }
  if (user?.avatar_url && !err) {
    return (
      <div style={base} onClick={onClick} title="Editar perfil">
        <img src={user.avatar_url} alt={initial} onError={() => setErr(true)}
          style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
      </div>
    )
  }
  return (
    <div style={{ ...base, background: 'var(--accent-dim)', color: 'var(--accent)', fontSize: size * 0.38, fontWeight: 700 }}
      onClick={onClick} title="Editar perfil">
      {initial}
    </div>
  )
}

// ─── Profile Modal ────────────────────────────────────────────────────────────
function ProfileModal({ user, onClose, onSave }) {
  const [form, setForm]           = useState({ full_name: user?.full_name || '', avatar_url: user?.avatar_url || '', current: '', password: '', confirm: '' })
  const [tab, setTab]             = useState('upload')   // upload | url
  const [preview, setPreview]     = useState(user?.avatar_url || null)
  const [previewErr, setPreviewErr] = useState(false)
  const [showPwd, setShowPwd]     = useState(false)
  const [saving, setSaving]       = useState(false)
  const [uploading, setUploading] = useState(false)
  const fileRef = useRef(null)
  const { addToast } = useToast()

  // Upload file directly
  const handleFile = async (e) => {
    const file = e.target.files[0]
    if (!file) return
    if (file.size > 2 * 1024 * 1024) { addToast('Máximo 2MB', 'error'); return }
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await api.post('/api/auth/avatar', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      const dataUrl = res.data.avatar_url
      setPreview(dataUrl)
      setPreviewErr(false)
      setForm(f => ({ ...f, avatar_url: dataUrl }))
      addToast('Foto actualizada', 'success')
      onSave({ avatar_url: dataUrl })
    } catch (err) {
      addToast(err.response?.data?.detail || 'Error al subir foto', 'error')
    } finally { setUploading(false) }
  }

  const save = async () => {
    if (showPwd && form.password) {
      if (!form.current) { addToast('Ingresa tu contraseña actual', 'error'); return }
      if (form.password.length < 8 || form.password.length > 72) {
        addToast('La nueva contraseña debe tener entre 8 y 72 caracteres', 'error'); return
      }
      if (form.password !== form.confirm) { addToast('Las contraseñas no coinciden', 'error'); return }
    }
    setSaving(true)
    try {
      const payload = { full_name: form.full_name, avatar_url: form.avatar_url || null }
      if (showPwd && form.password) { payload.current_password = form.current; payload.new_password = form.password }
      const res = await api.put('/api/auth/profile', payload)
      addToast('Perfil guardado', 'success')
      onSave({ full_name: res.data.full_name, avatar_url: res.data.avatar_url })
      onClose()
    } catch (err) {
      const detail = err.response?.data?.detail
      addToast(typeof detail === 'string' ? detail : (detail?.[0]?.msg || 'Error al guardar'), 'error')
    } finally { setSaving(false) }
  }

  const initial = (form.full_name || user?.username || '?')[0].toUpperCase()

  return (
    <div className="modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal" style={{ maxWidth: 420 }}>
        <div className="modal-header">
          <span className="modal-title">Mi perfil</span>
          <button className="btn btn-ghost btn-icon btn-sm" onClick={onClose}><X size={14}/></button>
        </div>

        {/* Avatar preview */}
        <div style={{ textAlign: 'center', marginBottom: 20 }}>
          <div style={{ position: 'relative', display: 'inline-block' }}>
            {preview && !previewErr
              ? <img src={preview} alt="preview" onError={() => setPreviewErr(true)}
                  style={{ width: 76, height: 76, borderRadius: '50%', objectFit: 'cover', border: '3px solid var(--accent)' }} />
              : <div style={{ width: 76, height: 76, borderRadius: '50%', background: 'var(--accent-dim)', border: '3px solid var(--accent)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 28, fontWeight: 700, color: 'var(--accent)' }}>
                  {initial}
                </div>
            }
            {/* Camera badge */}
            <div onClick={() => fileRef.current?.click()} style={{ position: 'absolute', bottom: 0, right: 0, width: 24, height: 24, background: 'var(--accent)', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', border: '2px solid var(--bg-surface)' }}>
              <Camera size={12} color="#0d1117"/>
            </div>
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>
            {ROLE_LABELS[user?.role] || user?.role}
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {/* Nombre */}
          <div className="form-group">
            <label className="form-label">Nombre completo</label>
            <input className="form-input" value={form.full_name}
              onChange={e => setForm({...form, full_name: e.target.value})}
              placeholder="Nombre Apellido" />
          </div>

          {/* Foto — tabs upload vs URL */}
          <div>
            <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>Foto de perfil</div>
            <div style={{ display: 'flex', gap: 6, marginBottom: 10 }}>
              {[{ key:'upload', label:'Subir foto', icon: Upload }, { key:'url', label:'Pegar URL', icon: LinkIcon }].map(t => (
                <button key={t.key} onClick={() => setTab(t.key)} style={{ display:'flex', alignItems:'center', gap:5, padding:'5px 12px', borderRadius:6, border:'1px solid', borderColor: tab===t.key?'var(--accent)':'var(--border)', background: tab===t.key?'var(--accent-dim)':'transparent', color: tab===t.key?'var(--accent)':'var(--text-secondary)', fontSize:12, fontWeight:500, cursor:'pointer' }}>
                  <t.icon size={12}/>{t.label}
                </button>
              ))}
            </div>

            {tab === 'upload' && (
              <div>
                <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" style={{ display:'none' }} onChange={handleFile} />
                <button className="btn btn-ghost" style={{ width:'100%', justifyContent:'center', gap:8, padding:'14px', border:'2px dashed var(--border)', borderRadius:8 }}
                  onClick={() => fileRef.current?.click()} disabled={uploading}>
                  {uploading
                    ? 'Subiendo foto…'
                    : <><Upload size={16}/> Seleccionar foto desde tu PC</>
                  }
                </button>
                <div style={{ fontSize:11, color:'var(--text-muted)', marginTop:5, textAlign:'center' }}>JPG, PNG o WEBP · máximo 2MB</div>
              </div>
            )}

            {tab === 'url' && (
              <div className="form-group">
                <input className="form-input" value={form.avatar_url}
                  onChange={e => { setForm({...form, avatar_url: e.target.value}); setPreview(e.target.value); setPreviewErr(false) }}
                  placeholder="https://i.imgur.com/tuimagen.jpg" />
                <div style={{ fontSize:11, color:'var(--text-muted)', marginTop:4 }}>
                  Usa el link <b>directo</b> de la imagen (que termine en .jpg o .png)
                </div>
              </div>
            )}
          </div>

          {/* Cambiar contraseña */}
          <div>
            <button className="btn btn-ghost btn-sm" style={{ gap:6, color: showPwd?'var(--warning)':'var(--text-secondary)' }}
              onClick={() => { setShowPwd(!showPwd); setForm({...form, current:'', password:'', confirm:''}) }}>
              <KeyRound size={13}/>
              {showPwd ? 'Cancelar cambio de contraseña' : 'Cambiar contraseña'}
            </button>
            {showPwd && (
              <div style={{ display:'flex', flexDirection:'column', gap:10, marginTop:10 }}>
                <div className="form-group">
                  <label className="form-label">Contraseña actual</label>
                  <input className="form-input" type="password" value={form.current}
                    onChange={e => setForm({...form, current:e.target.value})} autoFocus />
                </div>
                <div className="form-group">
                  <label className="form-label">Nueva contraseña</label>
                  <input className="form-input" type="password" value={form.password}
                    onChange={e => setForm({...form, password:e.target.value})} placeholder="8 a 72 caracteres" />
                </div>
                <div className="form-group">
                  <label className="form-label">Confirmar</label>
                  <input className="form-input" type="password" value={form.confirm}
                    onChange={e => setForm({...form, confirm:e.target.value})} placeholder="Repite la contraseña" />
                  {form.confirm && form.password !== form.confirm &&
                    <div style={{ fontSize:11, color:'var(--danger)', marginTop:3 }}>Las contraseñas no coinciden</div>}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="modal-footer">
          <button className="btn btn-ghost" onClick={onClose}>Cancelar</button>
          <button className="btn btn-primary" onClick={save} disabled={saving}>
            {saving ? 'Guardando…' : <><Save size={13}/> Guardar cambios</>}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Campana de alertas (HU-017): contador de no leídas, cada 60 s y al navegar ─
function AlertBell({ className = '' }) {
  const [count, setCount] = useState(0)
  const location = useLocation()
  useEffect(() => {
    let alive = true
    const load = () => api.get('/api/alerts/summary')
      .then(r => { if (alive) setCount(r.data.unread_total) })
      .catch(() => {})
    load()
    const timer = setInterval(load, 60000)
    return () => { alive = false; clearInterval(timer) }
  }, [location.pathname])
  return (
    <NavLink to="/company/alerts" className={className} title={count ? `${count} alerta(s) sin leer` : 'Alertas'}
      style={{ marginLeft: 'auto', position: 'relative', display: 'inline-flex', color: 'var(--text-secondary)' }}>
      <Bell size={17} />
      {count > 0 && (
        <span style={{ position: 'absolute', top: -7, right: -9, minWidth: 16, height: 16, padding: '0 4px', borderRadius: 8,
          background: 'var(--danger)', color: '#fff', fontSize: 10, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {count > 99 ? '99+' : count}
        </span>
      )}
    </NavLink>
  )
}

// ─── Layout ───────────────────────────────────────────────────────────────────
export default function Layout({ children, isAdmin = false, theme = '' }) {
  const { user, logout, updateUser } = useAuth()
  const navigate = useNavigate()
  const [showProfile, setShowProfile] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)   // barra lateral en pantallas < 900 px
  const location = useLocation()
  // modo dark 
  const [themeMode, setThemeMode] = useState(
    localStorage.getItem('theme') || 'dark'
  )

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', themeMode)
    localStorage.setItem('theme', themeMode)
  }, [themeMode])


  // El menú móvil se cierra al navegar y con Escape
  useEffect(() => { setMenuOpen(false) }, [location.pathname])
  useEffect(() => {
    if (!menuOpen) return undefined
    const onKey = (e) => { if (e.key === 'Escape') setMenuOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [menuOpen])

  const navItems = isAdmin
    ? ADMIN_NAV
    : (user?.role === 'inventory_manager' ? INVENTORY_MANAGER_NAV : COMPANY_NAV)
  const currentUser = user

  const handleLogout = () => { logout(); navigate('/login') }

  return (
    <div className={`app-layout ${theme}`}>
      {menuOpen && <div className="sidebar-backdrop" onClick={() => setMenuOpen(false)} aria-hidden="true" />}
      <nav className={`sidebar${menuOpen ? ' open' : ''}`} aria-label="Menú principal">
        <div className="sidebar-logo">
          <span style={{ width:26, height:26, background:'var(--accent-dim)', border:'1px solid var(--accent)', borderRadius:6, display:'inline-flex', alignItems:'center', justifyContent:'center', fontSize:12, fontWeight:700, color:'var(--accent)', flexShrink:0 }}>S</span>
          {/* name the layout */}
          {isAdmin ? 'IMVEX' : 'Inventario'}
          {!isAdmin && ['company_admin', 'inventory_manager'].includes(user?.role) && <AlertBell className="bell-desktop" />}
          <button className="btn btn-ghost btn-icon btn-sm sidebar-close" onClick={() => setMenuOpen(false)} aria-label="Cerrar menú">
            <X size={15}/>
          </button>
        </div>
        <div style={{ flex:1, padding:'8px 0' }}>
          {navItems.map((item, i) => {
            if (item.section) return <div key={i} className="sidebar-section">{item.section}</div>
            return (
              <NavLink key={item.to} to={item.to} end={item.end}
                className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                <item.icon size={15}/>{item.label}
              </NavLink>
            )
          })}
        </div>
        {/* Theme Switch */}
        <div
          style={{
            padding: '10px 12px',
            borderTop: '1px solid var(--border)',
          }}
        >
          <button
            className="btn btn-ghost"
            style={{
              width: '100%',
              justifyContent: 'flex-start',
              gap: 8,
            }}
            onClick={() =>
              setThemeMode(themeMode === 'dark' ? 'light' : 'dark')
            }
          >
            {themeMode === 'dark'
              ? <Sun size={15} />
              : <Moon size={15} />
            }

            {themeMode === 'dark'
              ? 'Modo claro'
              : 'Modo oscuro'
            }
          </button>
        </div>
        {/* User info */}
        <div style={{ padding:'10px 12px', borderTop:'1px solid var(--border)', display:'flex', alignItems:'center', gap:9 }}>
          <Avatar user={currentUser} size={34} onClick={() => setShowProfile(true)} />
          <div style={{ flex:1, minWidth:0 }}>
            <div style={{ fontSize:12, fontWeight:600, color:'var(--text-primary)', overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap', cursor:'pointer' }}
              onClick={() => setShowProfile(true)}>
              {currentUser?.full_name || currentUser?.username}
            </div>
            <div style={{ fontSize:11, color:'var(--text-muted)' }}>
              {ROLE_LABELS[currentUser?.role] || currentUser?.role}
            </div>
          </div>
          <button className="btn btn-ghost btn-icon btn-sm" onClick={handleLogout} title="Cerrar sesión" style={{ padding:5, flexShrink:0 }}>
            <LogOut size={14}/>
          </button>
        </div>
      </nav>

      <main className="main-content">
        <header className="mobile-topbar">
          <button className="btn btn-ghost btn-icon" onClick={() => setMenuOpen(true)} aria-label="Abrir menú"
            aria-expanded={menuOpen}>
            <Menu size={18}/>
          </button>
          <span style={{ fontWeight: 700, color: 'var(--accent)' }}>{isAdmin ? 'IMVEX' : 'Inventario'}</span>
          {!isAdmin && ['company_admin', 'inventory_manager'].includes(user?.role) && <AlertBell className="bell-mobile" />}
        </header>
        <div className="page-body">{children}</div>
      </main>

      {showProfile && (
        <ProfileModal
          user={currentUser}
          onClose={() => setShowProfile(false)}
          onSave={updateUser}
        />
      )}
    </div>
  )
}
