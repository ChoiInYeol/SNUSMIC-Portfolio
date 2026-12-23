"use client"

import { useCallback, useSyncExternalStore } from "react"

/** What a reader set once and expects to find again: kept on the device, never sent anywhere. */
const listeners = new Set<() => void>()
const unsaved = new Map<string, string>() // where storage is blocked it lasts as long as the page

function subscribe(listener: () => void) {
  listeners.add(listener)
  window.addEventListener("storage", listener) // set in another tab
  return () => { listeners.delete(listener); window.removeEventListener("storage", listener) }
}

function stored(key: string): string | null {
  try { return window.localStorage.getItem(key) } catch { return null }
}

/** The server's HTML shows the fallback; what was kept follows once the page runs. */
export function useRemembered(key: string, fallback: string): [string, (next: string) => void] {
  const value = useSyncExternalStore(subscribe, () => unsaved.get(key) ?? stored(key) ?? fallback, () => fallback)
  const set = useCallback((next: string) => {
    try { window.localStorage.setItem(key, next) } catch { unsaved.set(key, next) }
    for (const listener of listeners) listener()
  }, [key])
  return [value, set]
}
