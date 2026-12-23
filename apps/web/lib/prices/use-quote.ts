"use client"

import { useCallback, useSyncExternalStore } from "react"

import type { Quote } from "@/lib/prices/contract"
import { INSTRUMENTS, isInstrument } from "@/lib/prices/instruments"
import { isMoving } from "@/lib/prices/session"
import { createQuotes } from "@/lib/prices/store"

const marketOf = (key: string) => (isInstrument(key) ? INSTRUMENTS[key].market : /^\d/.test(key) ? "KR" : "US")

const store = createQuotes({
  fetch: (...args) => fetch(...args),
  now: Date.now,
  visible: () => document.visibilityState === "visible",
  moving: (keys) => keys.some((key) => isMoving(marketOf(key))),
  after: (run, ms) => setTimeout(run, ms),
  cancel: (timer) => clearTimeout(timer as number),
})
if (typeof document !== "undefined") document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && store.wake())

/** The latest price of a share (by ticker) or of an instrument (lib/prices/instruments.ts); undefined until it arrives and when there is none. */
export function useQuote(key: string | null): Quote | undefined {
  const watch = useCallback((notify: () => void) => (key ? store.watch(key, notify) : () => {}), [key])
  return useSyncExternalStore(watch, () => (key ? store.get(key) : undefined), () => undefined)
}
