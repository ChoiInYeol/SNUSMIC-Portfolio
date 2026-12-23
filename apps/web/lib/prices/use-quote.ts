"use client"

import { useCallback, useMemo, useSyncExternalStore } from "react"

import type { Quote } from "@/lib/prices/contract"
import { INSTRUMENTS, isInstrument } from "@/lib/prices/instruments"
import { isMoving, movesAt } from "@/lib/prices/session"
import { createQuotes } from "@/lib/prices/store"

const marketOf = (key: string) => (isInstrument(key) ? INSTRUMENTS[key].market : /^\d/.test(key) ? "KR" : "US")

const store = createQuotes({
  fetch: (...args) => fetch(...args),
  now: Date.now,
  visible: () => document.visibilityState === "visible",
  moving: (key, at) => isMoving(marketOf(key), new Date(at)),
  movesAt: (key, at) => movesAt(marketOf(key), new Date(at)),
  after: (run, ms) => setTimeout(run, ms),
  cancel: (timer) => clearTimeout(timer as number),
})
if (typeof document !== "undefined") document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && store.wake())

/** The latest price of a share (by ticker) or of an instrument (lib/prices/instruments.ts); undefined until it arrives and when there is none. */
export function useQuote(key: string | null): Quote | undefined {
  const watch = useCallback((notify: () => void) => (key ? store.watch(key, notify) : () => {}), [key])
  return useSyncExternalStore(watch, () => (key ? store.get(key) : undefined), () => undefined)
}

const NONE: Record<string, Quote> = {}

/** Several at once, for sums and rankings: those that have arrived, by key. The same object until one of them changes. */
export function useQuotes(keys: string[]): Record<string, Quote> {
  const list = [...new Set(keys)].sort().join()
  const [watch, read] = useMemo(() => {
    const wanted = list.split(",").filter(Boolean)
    let held = NONE
    return [
      (notify: () => void) => { const stops = wanted.map((key) => store.watch(key, notify)); return () => stops.forEach((stop) => stop()) },
      () => {
        const now = wanted.map((key) => store.get(key))
        if (now.some((quote, i) => quote !== held[wanted[i]!])) held = Object.fromEntries(wanted.flatMap((key, i) => (now[i] ? [[key, now[i]]] : [])))
        return held
      },
    ]
  }, [list])
  return useSyncExternalStore(watch, read, () => NONE)
}
