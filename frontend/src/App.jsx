import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './contexts/AuthContext'

import Login            from './pages/Login'
import ForgotPassword   from './pages/ForgotPassword'
import ResetPassword    from './pages/ResetPassword'
import AdminDashboard   from './pages/admin/Dashboard'
import AdminCompanies   from './pages/admin/Companies'
import CompanyDashboard from './pages/company/Dashboard'
import Products         from './pages/company/Products'
import Categories       from './pages/company/Categories'
import Sales            from './pages/company/Sales'
import Inventory        from './pages/company/Inventory'
import Users            from './pages/company/Users'
import Import           from './pages/company/Import'
import Suppliers        from './pages/company/Suppliers'
import Kardex           from './pages/company/Kardex'
import AbcReport        from './pages/company/AbcReport'
import Parameters       from './pages/company/Parameters'
import Alerts           from './pages/company/Alerts'
import DeadStock        from './pages/company/DeadStock'
import Reports          from './pages/company/Reports'
import POS              from './pages/pos/POS'

function homeFor(role) {
  if (role === 'superadmin') return '/admin'
  if (role === 'company_user') return '/pos'
  if (role === 'inventory_manager') return '/company/inventory'
  return '/company'
}

function RequireAuth({ children, allowedRoles }) {
  const { user, loading } = useAuth()
  if (loading) return <Cargando />
  if (!user) return <Navigate to="/login" replace />
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    // Redirect to their home
    return <Navigate to={homeFor(user.role)} replace />
  }
  return children
}

function Cargando() {
  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
      Verificando sesión…
    </div>
  )
}

function HomeRedirect() {
  const { user, loading } = useAuth()
  if (loading) return <Cargando />
  if (!user) return <Navigate to="/login" replace />
  return <Navigate to={homeFor(user.role)} replace />
}

export default function App() {
  const { user, loading } = useAuth()

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomeRedirect />} />

        {/* Login — redirige si ya está autenticado */}
        <Route path="/login" element={
          loading ? <Cargando /> : (user ? <HomeRedirect /> : <Login />)
        } />

        {/* Recuperación de contraseña — públicas */}
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />

        {/* ── Superadmin ── */}
        <Route path="/admin" element={
          <RequireAuth allowedRoles={['superadmin']}><AdminDashboard /></RequireAuth>
        } />
        <Route path="/admin/companies" element={
          <RequireAuth allowedRoles={['superadmin']}><AdminCompanies /></RequireAuth>
        } />

        {/* ── Company Admin ── */}
        <Route path="/company" element={
          <RequireAuth allowedRoles={['company_admin']}><CompanyDashboard /></RequireAuth>
        } />
        <Route path="/company/products" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Products /></RequireAuth>
        } />
        <Route path="/company/categories" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Categories /></RequireAuth>
        } />
        <Route path="/company/sales" element={
          <RequireAuth allowedRoles={['company_admin']}><Sales /></RequireAuth>
        } />
        <Route path="/company/users" element={
          <RequireAuth allowedRoles={['company_admin']}><Users /></RequireAuth>
        } />
        <Route path="/company/import" element={
          <RequireAuth allowedRoles={['company_admin']}><Import /></RequireAuth>
        } />
        <Route path="/company/suppliers" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Suppliers /></RequireAuth>
        } />
        <Route path="/company/kardex" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Kardex /></RequireAuth>
        } />
        <Route path="/company/abc" element={
          <RequireAuth allowedRoles={['company_admin']}><AbcReport /></RequireAuth>
        } />
        <Route path="/company/parameters" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Parameters /></RequireAuth>
        } />
        <Route path="/company/alerts" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Alerts /></RequireAuth>
        } />
        <Route path="/company/dead-stock" element={
          <RequireAuth allowedRoles={['company_admin']}><DeadStock /></RequireAuth>
        } />
        <Route path="/company/reports" element={
          <RequireAuth allowedRoles={['company_admin']}><Reports /></RequireAuth>
        } />
        <Route path="/company/inventory" element={
          <RequireAuth allowedRoles={['company_admin', 'inventory_manager']}><Inventory /></RequireAuth>
        } />

        {/* ── Cajero / POS ── */}
        <Route path="/pos" element={
          <RequireAuth allowedRoles={['company_user']}><POS /></RequireAuth>
        } />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
