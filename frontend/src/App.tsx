import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { LoginPage }              from './pages/LoginPage'
import { DashboardPage }          from './pages/DashboardPage'
import { ProductsPage }           from './pages/ProductsPage'
import { ClientsPage }            from './pages/ClientsPage'
import { VendorsPage }            from './pages/VendorsPage'
import { InvoicesPage }           from './pages/InvoicesPage'
import { InvoiceFormPage }        from './pages/InvoiceFormPage'
import { PurchasesPage }          from './pages/PurchasesPage'
import { PurchaseFormPage }       from './pages/PurchaseFormPage'
import { PaymentsPage }           from './pages/PaymentsPage'
import { ReportsPage }            from './pages/ReportsPage'
import { SettingsPage }           from './pages/SettingsPage'
import { StockPage }              from './pages/StockPage'
import { ExpensesPage }           from './pages/ExpensesPage'
import { CreditNotesPage }        from './pages/CreditNotesPage'
import { FinancialYearPage }      from './pages/FinancialYearPage'
import { AccountingPage }         from './pages/AccountingPage'
import { ShiftsPage }             from './pages/ShiftsPage'
import { BankReconciliationPage } from './pages/BankReconciliationPage'
import { TDSPage }                from './pages/TDSPage'
import { PayrollPage }            from './pages/PayrollPage'
import { FixedAssetsPage }        from './pages/FixedAssetsPage'
import { AIAssistantPage }        from './pages/AIAssistantPage'
import { TallyImportPage }        from './pages/TallyImportPage'
import { UsersPage }              from './pages/UsersPage'
import { Layout }                 from './components/Layout'
import { ProtectedRoute }         from './components/ProtectedRoute'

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
          <Route path="/dashboard"           element={<DashboardPage />} />
          <Route path="/products"            element={<ProductsPage />} />
          <Route path="/clients"             element={<ClientsPage />} />
          <Route path="/vendors"             element={<VendorsPage />} />
          <Route path="/invoices"            element={<InvoicesPage />} />
          <Route path="/invoices/new"        element={<InvoiceFormPage />} />
          <Route path="/invoices/:id"        element={<InvoiceFormPage />} />
          <Route path="/purchases"           element={<PurchasesPage />} />
          <Route path="/purchases/new"       element={<PurchaseFormPage />} />
          <Route path="/purchases/:id"       element={<PurchaseFormPage />} />
          <Route path="/payments"            element={<PaymentsPage />} />
          <Route path="/reports"             element={<ReportsPage />} />
          <Route path="/settings"            element={<SettingsPage />} />
          <Route path="/stock"               element={<StockPage />} />
          <Route path="/expenses"            element={<ExpensesPage />} />
          <Route path="/credit-notes"        element={<CreditNotesPage />} />
          <Route path="/financial-years"     element={<FinancialYearPage />} />
          <Route path="/accounting"          element={<AccountingPage />} />
          <Route path="/shifts"              element={<ShiftsPage />} />
          <Route path="/bank-reconciliation" element={<BankReconciliationPage />} />
          <Route path="/tds"                 element={<TDSPage />} />
          <Route path="/payroll"             element={<PayrollPage />} />
          <Route path="/fixed-assets"        element={<FixedAssetsPage />} />
          <Route path="/ai-assistant"        element={<AIAssistantPage />} />
          <Route path="/tally-import"        element={<TallyImportPage />} />
          <Route path="/users"               element={<UsersPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
