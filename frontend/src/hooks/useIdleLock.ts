import { useEffect, useRef, useCallback } from 'react'

const IDLE_TIMEOUT_MS = 15 * 60 * 1000  // 15 minutes

const ACTIVITY_EVENTS = [
  'mousemove', 'mousedown', 'keydown', 'touchstart', 'scroll', 'click',
] as const

/**
 * Calls `onLock` after IDLE_TIMEOUT_MS of inactivity.
 * Resets the timer on any user interaction event.
 */
export function useIdleLock(onLock: () => void): void {
  const timerRef   = useRef<ReturnType<typeof setTimeout> | null>(null)
  const onLockRef  = useRef(onLock)
  onLockRef.current = onLock

  const reset = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => onLockRef.current(), IDLE_TIMEOUT_MS)
  }, [])

  useEffect(() => {
    reset()
    ACTIVITY_EVENTS.forEach(e => window.addEventListener(e, reset, { passive: true }))
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
      ACTIVITY_EVENTS.forEach(e => window.removeEventListener(e, reset))
    }
  }, [reset])
}
