import type { Quote } from "./contract.ts"
import { MAX_KEYS } from "./instruments.ts"

/**
 * Latest prices for whatever is on the screen. Each component says which key it shows; the keys asked for within a
 * moment go out together, sorted so that readers of the same page share one answer at the CDN. In a visible tab prices
 * are asked for again every minute while their market is open, once more after it has closed, and when it opens again.
 * The schema that checks an answer comes with the first one: it weighs more than everything else here.
 */
const GATHER = 40 // ms to wait for the page's other components
const EVERY = 60_000
const LONGEST_WAIT = 10 * 60_000 // between tries while the service is down, and between looks at the clock while no market is open
const PATIENCE = 15_000 // for one answer

export type Deps = {
  fetch: typeof fetch
  now: () => number
  visible: () => boolean
  /** Whether the price of a key can change at a moment (ms), and when it starts to again. */
  moving: (key: string, at: number) => boolean
  movesAt: (key: string, at: number) => number
  after: (run: () => void, ms: number) => unknown
  cancel: (timer: unknown) => void
}

export function createQuotes(deps: Deps) {
  const values = new Map<string, Quote>()
  const watchers = new Map<string, Set<() => void>>()
  const asked = new Map<string, number>() // when each key was last answered
  let timer: unknown = null, due = Infinity, failures = 0, busy = false, again = false

  function plan(ms: number) {
    const at = deps.now() + ms
    if (timer !== null && due <= at) return
    if (timer !== null) deps.cancel(timer)
    due = at
    timer = deps.after(() => { timer = null; due = Infinity; void refresh() }, ms)
  }

  /** Never asked for, or asked for a while ago while its market was open then or is now: a price from before the close is not the close. */
  function isDue(key: string, now: number) {
    const last = asked.get(key)
    return last === undefined || (now - last > EVERY * 0.9 && (deps.moving(key, last) || deps.moving(key, now)))
  }

  async function refresh() {
    if (busy) { again = true; return }
    if (!deps.visible()) return
    const wanted = [...watchers.keys()].filter((key) => isDue(key, deps.now())).sort()
    if (wanted.length) {
      busy = true
      const groups = Array.from({ length: Math.ceil(wanted.length / MAX_KEYS) }, (_, i) => wanted.slice(i * MAX_KEYS, (i + 1) * MAX_KEYS))
      const done = await Promise.all(groups.map((group) => load(group).then(() => true, () => false)))
      busy = false
      failures = done.includes(false) ? failures + 1 : 0
    }
    if (again) { again = false; plan(GATHER) }
    if (!watchers.size) return
    const now = deps.now(), keys = [...watchers.keys()]
    if (failures) plan(Math.min(EVERY * 2 ** (failures - 1), LONGEST_WAIT))
    else if (keys.some((key) => deps.moving(key, now))) plan(EVERY)
    else plan(Math.min(LONGEST_WAIT, ...keys.map((key) => deps.movesAt(key, now) - now))) // a long timer would sleep with the computer
  }

  async function load(keys: string[]) {
    const [response, { QuotesSchema }] = await Promise.all([
      deps.fetch(`/api/quotes?of=${keys.map(encodeURIComponent).join(",")}`, { signal: AbortSignal.timeout(PATIENCE) }), import("./contract.ts"),
    ])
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
      plan(GATHER)
      return () => {
        mine.delete(notify)
        if (!mine.size) watchers.delete(key)
      }
    },
    /** Call when the tab becomes visible again. */
    wake: () => plan(GATHER),
  }
}
