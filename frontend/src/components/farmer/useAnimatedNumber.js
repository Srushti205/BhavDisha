import { useEffect, useRef, useState } from 'react'

/**
 * Smoothly animates numeric values (e.g., ₹ Take-Home Cash) using ease-out cubic.
 */
export function useAnimatedNumber(target, duration = 340) {
  const [display, setDisplay] = useState(target)
  const fromRef = useRef(target)
  const rafRef = useRef(null)

  useEffect(() => {
    const startVal = fromRef.current
    const diff = target - startVal
    if (Math.abs(diff) < 1) {
      fromRef.current = target
      setDisplay(target)
      return undefined
    }

    const startTime = performance.now()
    const tick = (now) => {
      const progress = Math.min(1, (now - startTime) / duration)
      const eased = 1 - Math.pow(1 - progress, 3)
      const current = startVal + diff * eased
      fromRef.current = current
      setDisplay(current)
      if (progress < 1) {
        rafRef.current = requestAnimationFrame(tick)
      } else {
        fromRef.current = target
        setDisplay(target)
      }
    }

    rafRef.current = requestAnimationFrame(tick)
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current)
    }
  }, [target, duration])

  return display
}
