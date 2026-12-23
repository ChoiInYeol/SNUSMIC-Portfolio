"use client"

import { useSearchParams } from "next/navigation"
import { useCallback, useEffect, useSyncExternalStore } from "react"

import { pressed, readOrder, writeOrder } from "@/lib/order"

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

/** Sets several values of the address at once; null takes one out. */
export function setQuery(patch: Record<string, string | null>) {
  const params = new URLSearchParams(window.location.search)
  for (const [key, value] of Object.entries(patch)) {
    if (value === null) params.delete(key)
    else params.set(key, value)
  }
  const query = params.toString()
  window.history.replaceState(null, "", `${window.location.pathname}${query && `?${query}`}${window.location.hash}`)
  publish(query && `?${query}`)
}

/** The whole query, for a view made of many values. Empty in the server's HTML. */
export const useQueryText = (): string => useSyncExternalStore(subscribe, () => search, () => "")

/** One value of the address's query. Setting the fallback, or null, removes it from the address. */
export function useQueryState(key: string, fallback: string): [string, (next: string | null) => void] {
  const read = () => new URLSearchParams(search).get(key) ?? fallback
  const value = useSyncExternalStore(subscribe, read, () => fallback)
  const set = useCallback((next: string | null) => setQuery({ [key]: next === fallback ? null : next }), [key, fallback])
  return [value, set]
}

/** A table's order, kept in the address. `press` is a press on a column's title; `pick` takes a column in its own order. */
export function useOrder<K extends string>(param: string, keys: readonly K[], first: K) {
  const [text, pick] = useQueryState(param, first), order = readOrder(text, keys, first)
  return { ...order, pick, press: (key: K) => pick(writeOrder(pressed(order, key))) }
}
