import { useCallback, useEffect, useState } from 'react'

export function useRateLimitCooldown() {
  const [secondsRemaining, setSecondsRemaining] = useState(0)

  useEffect(() => {
    if (secondsRemaining <= 0) {
      return undefined
    }
    const timer = window.setTimeout(() => {
      setSecondsRemaining((prev) => Math.max(0, prev - 1))
    }, 1000)
    return () => window.clearTimeout(timer)
  }, [secondsRemaining])

  const triggerCooldown = useCallback((seconds) => {
    const parsed = Number(seconds)
    if (Number.isFinite(parsed) && parsed > 0) {
      setSecondsRemaining(Math.min(60, Math.ceil(parsed)))
    }
  }, [])

  const clearCooldown = useCallback(() => {
    setSecondsRemaining(0)
  }, [])

  return {
    secondsRemaining,
    isCoolingDown: secondsRemaining > 0,
    triggerCooldown,
    clearCooldown,
  }
}
