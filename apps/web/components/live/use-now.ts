"use client"

import { useSyncExternalStore } from "react"

const STEP = 30_000
const listeners = new Set<() => void>()
let timer: ReturnType<typeof setInterval> | null = null
const wake = () => listeners.forEach((listener) => listener())

function subscribe(listener: () => void) {
  listeners.add(listener)
  if (!timer) {
    timer = setInterval(wake, STEP)
    document.addEventListener("visibilitychange", wake) // timers sleep in a hidden tab
  }
  return () => {
    listeners.delete(listener)
    if (listeners.size || !timer) return
    clearInterval(timer)
    timer = null
    document.removeEventListener("visibilitychange", wake)
  }
}

/** The time, to the half minute. Null in the server's HTML, which is built hours before it is read. */
export function useNow(): Date | null {
  const step = useSyncExternalStore(subscribe, () => Math.floor(Date.now() / STEP), () => null)
  return step === null ? null : new Date(step * STEP)
}
