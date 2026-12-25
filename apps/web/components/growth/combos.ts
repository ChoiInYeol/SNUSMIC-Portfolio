import { differ } from "@/lib/closeness"
import type { Growth } from "@/lib/schemas"

/** One way to combine the conditions: its choice on each, and how it did against the KOSPI. */
export type Combo = Growth["combos"][number]
export type Axes = Growth["axes"]
/** What the colours of the map are about: all years, one of them, or one state of the market. `at` is its place in the lists of the data. */
export type When = { kind: "all" } | { kind: "year" | "state"; at: number }

export const gapOf = (c: Pick<Combo, "gap" | "years" | "states">, when: When) => (when.kind === "all" ? c.gap : when.kind === "year" ? c.years[when.at]! : c.states[when.at]!)
export const meanOf = (values: number[]) => values.reduce((a, b) => a + b, 0) / (values.length || 1)
/** The signals of a combination, and the rest of its name: how many shares, how often they change, and when. */
export const partsOf = (c: Pick<Combo, "name">) => { const cut = c.name.indexOf(", "); return cut < 0 ? [c.name, ""] as const : [c.name.slice(0, cut), c.name.slice(cut + 2)] as const }
/** What one has to change to become another. */
export const changes = (axes: Axes, from: Combo, to: Combo) => differ(from.at, to.at).map((i) => ({ name: axes[i]!.name, value: axes[i]!.values[to.at[i]!]!, was: axes[i]!.values[from.at[i]!]! }))
