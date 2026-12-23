"use client"

import { useCallback, useSyncExternalStore } from "react"

import type { History } from "@/lib/prices/contract"

/** `none`: the price service does not know the share. `failed`: it did not answer, which another try may change. */
type PastPrices = { state: "loading" | "none" | "failed"; history: null } | { state: "ready"; history: History }

const LOADING: PastPrices = { state: "loading", history: null }
const FRESH = 10 * 60_000 // a page opened again after this asks for the bars once more, and keeps the old ones meanwhile
const WAIT = 20_000

const known = new Map<string, { value: PastPrices; at: number }>()
const listeners = new Map<string, Set<() => void>>()

function put(key: string, value: PastPrices) {
  known.set(key, { value, at: Date.now() })
  for (const listener of listeners.get(key) ?? []) listener()
}

async function load(key: string) {
  const before = known.get(key)?.value
  known.set(key, { value: before ?? LOADING, at: Date.now() })
  try {
    const [response, { HistorySchema }] = await Promise.all([fetch(`/api/prices/${encodeURIComponent(key)}`, { signal: AbortSignal.timeout(WAIT) }), import("@/lib/prices/contract")])
    if (response.status === 404) return put(key, { state: "none", history: null })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    put(key, { state: "ready", history: HistorySchema.parse(await response.json()) })
  } catch {
    if (before?.state !== "ready") put(key, { state: "failed", history: null })
  }
}

/** Daily bars of a share or an index, asked for once and shared by all that show them on the page. */
export function usePastPrices(key: string | null): PastPrices {
  const watch = useCallback((notify: () => void) => {
    if (!key) return () => {}
    const mine = listeners.get(key) ?? new Set()
    listeners.set(key, mine.add(notify))
    const entry = known.get(key)
    if (!entry || Date.now() - entry.at > FRESH) void load(key)
    return () => { mine.delete(notify) }
  }, [key])
  return useSyncExternalStore(watch, () => (key && known.get(key)?.value) || LOADING, () => LOADING)
}

export function retryPastPrices(key: string) {
  put(key, LOADING)
  void load(key)
}
