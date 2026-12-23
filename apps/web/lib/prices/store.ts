import type { Quote } from "./contract.ts"
import { MAX_KEYS } from "./instruments.ts"

/**
 * Latest prices for whatever is on the screen. Each component says which key it shows; the keys asked for within a
 * moment go out together, sorted so that readers of the same page share one answer at the CDN. Prices are asked for
 * again every minute while one of the markets is open and the tab is visible, and when the reader comes back to it.
 * The schema that checks an answer comes with the first one: it weighs more than everything else here.
 */
const GATHER = 40 // ms to wait for the page's other components
const EVERY = 60_000
const LONGEST_WAIT = 10 * 60_000 // between tries while the service is down

export type Deps = {
  fetch: typeof fetch
  now: () => number
  visible: () => boolean
  moving: (keys: string[]) => boolean
  after: (run: () => void, ms: number) => unknown
  cancel: (timer: unknown) => void
}

export function createQuotes(deps: Deps) {
  const values = new Map<string, Quote>()
  const watchers = new Map<string, Set<() => void>>()
  const asked = new Map<string, number>() // when each key was last answered
  let timer: unknown = null, due = Infinity, failures = 0, busy = false

  function plan(ms: number) {
    const at = deps.now() + ms
    if (timer !== null && due <= at) return
    if (timer !== null) deps.cancel(timer)
    due = at
    timer = deps.after(() => { timer = null; due = Infinity; void refresh() }, ms)
  }

  async function refresh() {
    if (busy) return plan(GATHER)
    if (!deps.visible()) return
    const keys = [...watchers.keys()].sort()
    const old = deps.now() - EVERY * 0.9
    const wanted = keys.filter((key) => !asked.has(key) || (asked.get(key)! < old && deps.moving([key])))
    if (wanted.length) {
      busy = true
      const groups = Array.from({ length: Math.ceil(wanted.length / MAX_KEYS) }, (_, i) => wanted.slice(i * MAX_KEYS, (i + 1) * MAX_KEYS))
      const done = await Promise.all(groups.map((group) => load(group).then(() => true, () => false)))
      busy = false
      failures = done.includes(false) ? failures + 1 : 0
    }
    if (!watchers.size) return
    if (failures) plan(Math.min(EVERY * 2 ** (failures - 1), LONGEST_WAIT))
    else if (deps.moving([...watchers.keys()])) plan(EVERY)
  }

  async function load(keys: string[]) {
    const [response, { QuotesSchema }] = await Promise.all([deps.fetch(`/api/quotes?of=${keys.map(encodeURIComponent).join(",")}`), import("./contract.ts")])
    if (!response.ok) throw new Error(`quotes: HTTP ${response.status}`)
    const { quotes } = QuotesSchema.parse(await response.json())
    for (const key of keys) {
      asked.set(key, deps.now())
      const next = quotes[key], was = values.get(key)
      if (!next || (was && was.at === next.at && was.price === next.price)) continue
      values.set(key, next)
      watchers.get(key)?.forEach((notify) => notify())
    }
  }

  return {
    get: (key: string) => values.get(key),
    watch(key: string, notify: () => void) {
      const mine = watchers.get(key) ?? new Set()
      watchers.set(key, mine.add(notify))
      if (!asked.has(key)) plan(GATHER)
      return () => {
        mine.delete(notify)
        if (!mine.size) watchers.delete(key)
      }
    },
    /** Call when the tab becomes visible again. */
    wake: () => plan(GATHER),
  }
}
