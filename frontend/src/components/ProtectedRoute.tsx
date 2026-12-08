import { useCallback } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { clearAuth, getToken } from '../lib/auth'
import { useIdleLock } from '../hooks/useIdleLock'
import type { ReactNode } from 'react'

function IdleGuard({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const handleLock = useCallback(() => {
    clearAuth()
    navigate('/login?locked=1', { replace: true })
  }, [navigate])
  useIdleLock(handleLock)
  return <>{children}</>
}

export function ProtectedRoute({ children }: { children: ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />
  return <IdleGuard>{children}</IdleGuard>
}
