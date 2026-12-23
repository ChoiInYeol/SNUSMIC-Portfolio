/**
 * Lists of share codes kept on this device: the watchlist, and the shares opened last. Every tab shows the same list,
 * and a browser that forbids storage still keeps it until the tab closes.
 */
export type Shelf = "watch" | "recent"
const KEYS: Record<Shelf, string> = { watch: "watch", recent: "recent" }
const MOST: Record<Shelf, number> = { watch: 100, recent: 8 }

type Storage = { getItem: (key: string) => string | null; setItem: (key: string, value: string) => void }

/** Whatever the storage holds, as a list of codes: anything else in it is dropped. */
export function parseShelf(raw: string | null, most: number): string[] {
  try {
    const value: unknown = JSON.parse(raw ?? "[]")
    return Array.isArray(value) ? [...new Set(value.filter((v): v is string => typeof v === "string" && /^[\w.-]{1,12}$/.test(v)))].slice(0, most) : []
  } catch {
    return []
  }
}

export function createShelves(storage: () => Storage) {
  const lists: Partial<Record<Shelf, string[]>> = {}
  const listeners = new Set<() => void>()
  const tell = () => { for (const listener of listeners) listener() }

  function get(shelf: Shelf): string[] {
    const list = lists[shelf]
    if (list) return list
    let raw: string | null = null
    try { raw = storage().getItem(KEYS[shelf]) } catch { /* storage is off */ }
    return (lists[shelf] = parseShelf(raw, MOST[shelf]))
  }

  function put(shelf: Shelf, next: string[]) {
    lists[shelf] = next.slice(0, MOST[shelf])
    try { storage().setItem(KEYS[shelf], JSON.stringify(lists[shelf])) } catch { /* full or off */ }
    tell()
  }

  return {
    get,
    /** To the front, once. */
    add: (shelf: Shelf, ticker: string) => { if (get(shelf)[0] !== ticker) put(shelf, [ticker, ...get(shelf).filter((t) => t !== ticker)]) },
    remove: (shelf: Shelf, ticker: string) => put(shelf, get(shelf).filter((t) => t !== ticker)),
    subscribe: (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener) } },
    /** Another tab wrote `key`; null means it cleared everything. */
    changed: (key: string | null) => {
      const hit = (Object.keys(KEYS) as Shelf[]).filter((shelf) => key === null || key === KEYS[shelf])
      for (const shelf of hit) delete lists[shelf]
      if (hit.length) tell()
    },
  }
}
