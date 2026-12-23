const listeners = new Set<() => void>()

/** The search in the header listens here, so that any part of the site can open it. */
export function onSearch(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
export const openSearch = () => { for (const listener of listeners) listener() }
