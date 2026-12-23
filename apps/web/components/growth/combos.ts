import { differ } from "@/lib/closeness"
import { pct } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

export type Period = { key: "old" | "seen" | "later"; role: string; span: string }
/** One way to combine the signals: its choice on every condition, and its yearly lead over the index in each period. */
export type Combo = { kind: "setting" | "best" | "start"; at: number[]; old: number; seen: number; later: number }
export type Axes = Growth["axes"]

/** The combinations come sorted by the last period, so a place in the list is a rank. */
export const nameOf = (combos: Combo[], i: number) => ({ start: "신호 묶음", best: "고른 기간 1위", setting: `그 뒤 ${i + 1}위` })[combos[i]!.kind]
export const lead = (value: number) => `${pct(value)}p`
export const meanOf = (values: number[]) => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : null)
/** The conditions in which one differs from another, and what each chose. */
export const changes = (axes: Axes, own: Combo, other: Combo) => differ(own.at, other.at).map((i) => ({ name: axes[i]!.name, value: axes[i]!.values[own.at[i]!]!, was: axes[i]!.values[other.at[i]!]! }))
