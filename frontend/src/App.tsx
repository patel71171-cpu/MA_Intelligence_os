import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth/AuthContext'
import { WorkspaceProvider } from './workspace/WorkspaceContext'
import { DealProvider } from './deals/DealContext'
import { Shell } from './app/Shell'
import { Spinner } from './components/ui'

import { OverviewPage } from './pages/OverviewPage'
import { DealsPage } from './pages/DealsPage'
import { ResearchPage } from './pages/ResearchPage'
import { ValuationPage } from './pages/ValuationPage'
import { MergerModelPage } from './pages/MergerModelPage'
import { RiskPage } from './pages/RiskPage'
import { LboPage } from './pages/LboPage'
import { IntegrationPage } from './pages/IntegrationPage'
import { ComparisonPage } from './pages/ComparisonPage'
import { ReportsPage } from './pages/ReportsPage'
import { AuditPage } from './pages/AuditPage'
import { SettingsPage } from './pages/SettingsPage'
import { LoginPage } from './pages/LoginPage'

function FullScreen({ label }: { label: string }) {
  return (
    <div className="flex h-full items-center justify-center bg-ink-950">
      <div className="w-64">
        <Spinner label={label} />
      </div>
    </div>
  )
}

/** Redirects to /login until a session is restored. */
function Protected() {
  const { user, loading } = useAuth()
  if (loading) return <FullScreen label="Restoring session" />
  if (!user) return <Navigate to="/login" replace />
  return <Shell />
}

/** Sends an already-authenticated user away from the login screen. */
function PublicOnly() {
  const { user, loading } = useAuth()
  if (loading) return <FullScreen label="Restoring session" />
  if (user) return <Navigate to="/" replace />
  return <LoginPage />
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <WorkspaceProvider>
          <DealProvider>
            <Routes>
              <Route path="/login" element={<PublicOnly />} />
              <Route element={<Protected />}>
                <Route path="/" element={<OverviewPage />} />
                <Route path="/deals" element={<DealsPage />} />
                <Route path="/research" element={<ResearchPage />} />
                <Route path="/valuation" element={<ValuationPage />} />
                <Route path="/merger" element={<MergerModelPage />} />
                <Route path="/risk" element={<RiskPage />} />
                <Route path="/lbo" element={<LboPage />} />
                <Route path="/integration" element={<IntegrationPage />} />
                <Route path="/comparison" element={<ComparisonPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/audit" element={<AuditPage />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </DealProvider>
        </WorkspaceProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}
