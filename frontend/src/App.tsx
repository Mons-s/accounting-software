import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { LoginPage }       from './pages/LoginPage'
import { DashboardPage }   from './pages/DashboardPage'
import { ProductsPage }    from './pages/ProductsPage'
import { ClientsPage }     from './pages/ClientsPage'
import { VendorsPage }     from './pages/VendorsPage'
import { InvoicesPage }      from './pages/InvoicesPage'
import { InvoiceFormPage }   from './pages/InvoiceFormPage'
import { PurchasesPage }     from './pages/PurchasesPage'
import { PurchaseFormPage }  from './pages/PurchaseFormPage'
import { PaymentsPage }      from './pages/PaymentsPage'
import { ReportsPage }       from './pages/ReportsPage'
import { SettingsPage }      from './pages/SettingsPage'
import { ComingSoonPage }    from './pages/ComingSoonPage'
import { Layout }          from './components/Layout'
import { ProtectedRoute }  from './components/ProtectedRoute'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard"          element={<DashboardPage />} />
          <Route path="/products"           element={<ProductsPage />} />
          <Route path="/clients"            element={<ClientsPage />} />
          <Route path="/vendors"            element={<VendorsPage />} />
          <Route path="/invoices"           element={<InvoicesPage />} />
          <Route path="/invoices/new"       element={<InvoiceFormPage />} />
          <Route path="/invoices/:id"       element={<InvoiceFormPage />} />
          <Route path="/purchases"          element={<PurchasesPage />} />
          <Route path="/purchases/new"      element={<PurchaseFormPage />} />
          <Route path="/purchases/:id"      element={<PurchaseFormPage />} />
          <Route path="/payments"           element={<PaymentsPage />} />
          <Route path="/reports"            element={<ReportsPage />} />
          <Route path="/settings"           element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
