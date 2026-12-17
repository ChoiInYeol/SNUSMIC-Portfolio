import type { OverfitRule } from "@/lib/schemas"

export type Layer = "base" | "median" | "beat" | "mdd"

/** One map with the wanted setting on each side; maps are stored once per pair. */
export function surface(rule: OverfitRule, across: number, down: number, layer: Layer): number[][] {
  const map = rule.maps.find((m) => m.axes.includes(across) && m.axes.includes(down) && across !== down)
  if (!map) return []
  const cells = map[layer]
  return map.axes[0] === down ? cells : (cells[0] ?? []).map((_, i) => cells.map((row) => row[i]!))
}

/** One setting changed alone, everything else as in use. */
export function along(rule: OverfitRule, key: string, layer: "base" | "mdd"): { label: string; used: boolean; value: number }[] {
  const at = rule.axes.findIndex((a) => a.key === key)
  const axis = rule.axes[at]
  if (!axis) return []
  const other = at === 0 ? 1 : 0
  const rows = surface(rule, other, at, layer)
  return axis.values.map((label, i) => ({ label, used: i === axis.used, value: rows[i]![rule.axes[other]!.used]! }))
}

/** Yes marks out of four. */
export const score = (rule: OverfitRule) => Object.values(rule.passed).filter(Boolean).length
