import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { changeLimit, placeLabels, spots } from "../lib/industry-map.ts"
import { MarketSchema } from "../lib/schemas.ts"

const market = MarketSchema.parse(JSON.parse(readFileSync(new URL("../data/market.json", import.meta.url), "utf8")))

for (const key of ["KR", "US"] as const) {
  test(`${key} industries stay clear of the corner captions and the selected one is named`, () => {
    const items = market.industries.filter((i) => i.market === key)
    const all = spots(items, changeLimit(items), new Set())
    for (const s of all) assert.ok(s.y > 11 && s.y < 89 && s.x >= 4 && s.x <= 96, `${s.item.name} at ${s.x}, ${s.y}`)
    const first = items[0]!.name
    const labels = placeLabels(all, new Set([first]), 700, 470)
    assert.ok(labels.some((l) => l.name === first))
    assert.equal(new Set(labels.map((l) => l.name)).size, labels.length)
  })
}
