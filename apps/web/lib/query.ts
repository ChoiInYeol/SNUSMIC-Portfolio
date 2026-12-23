"use client"

import { useSearchParams } from "next/navigation"
import { useCallback, useEffect, useSyncExternalStore } from "react"

/**
 * Filters kept in the address, so a view can be linked, reloaded and gone back to. The server's HTML shows the default
 * view; the address is read once the page runs, which is why pages stay static. <QuerySync> in the layout reports the
 * router's own navigation, so a link that only changes the query works too.
 */
let search = typeof window === "undefined" ? "" : window.location.search
const listeners = new Set<() => void>()
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener) } }

function publish(next: string) {
  if (next === search) return
  search = next
  for (const listener of listeners) listener()
}

export function QuerySync() {
  const query = useSearchParams().toString()
  useEffect(() => publish(query && `?${query}`), [query])
  return null
}

/** One value of the address's query. Setting the fallback, or null, removes it from the address. */
export function useQueryState(key: string, fallback: string): [string, (next: string | null) => void] {
  const read = () => new URLSearchParams(search).get(key) ?? fallback
  const value = useSyncExternalStore(subscribe, read, () => fallback)
  const set = useCallback((next: string | null) => {
    const params = new URLSearchParams(window.location.search)
    if (next === null || next === fallback) params.delete(key)
    else params.set(key, next)
    const query = params.toString()
    window.history.replaceState(null, "", `${window.location.pathname}${query && `?${query}`}${window.location.hash}`)
    publish(query && `?${query}`)
  }, [key, fallback])
  return [value, set]
}
