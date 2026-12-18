import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, getRoleHomeRoute, useAuth } from './context/AuthContext'
import LoginPage from './pages/auth/LoginPage'
import RegisterPage from './pages/auth/RegisterPage'
import CatererDashboard from './pages/caterer/CatererDashboard'
import ChefDashboard from './pages/chef/ChefDashboard'
import ClientDashboard from './pages/client/ClientDashboard'
import SupplierDashboard from './pages/supplier/SupplierDashboard'
import ProtectedRoute from './routes/ProtectedRoute'

function RootRedirect() {
  const { user, loading, isAuthenticated } = useAuth()
  if (loading) return null
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return <Navigate to={getRoleHomeRoute(user.role)} replace />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route element={<ProtectedRoute allowedRoles={['CATERER']} />}>
            <Route path="/caterer" element={<CatererDashboard />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['CLIENT']} />}>
            <Route path="/client" element={<ClientDashboard />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['HEAD_CHEF']} />}>
            <Route path="/chef" element={<ChefDashboard />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['SUPPLIER']} />}>
            <Route path="/supplier" element={<SupplierDashboard />} />
          </Route>

          <Route path="*" element={<RootRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
