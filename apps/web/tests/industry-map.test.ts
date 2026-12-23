import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { between, placeLabels, shortName, sizeOf, trail, xOf, yOf, type Dot, type Side } from "../lib/industry-map.ts"
import { framesOf, rotationOf } from "../lib/rotation.ts"
import { MarketSchema, SectorsSchema } from "../lib/schemas.ts"

const read = (file: string) => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const market = MarketSchema.parse(read("market")), sectors = SectorsSchema.parse(read("sectors"))

test("a dot passes through every week and never leaves the plot", () => {
  const points = [{ x: 10, y: 50 }, { x: 40, y: 20 }, { x: 60, y: 30 }, null, { x: 80, y: 60 }]
  assert.deepEqual(between(points, 1), points[1])
  assert.equal(between(points, 2.5), null)
  assert.equal(between(points, 3), null)
  assert.deepEqual(between(points, 4), points[4])
  assert.deepEqual(between(points, 0.5), { x: 25, y: 35 })
  assert.ok(yOf(80) >= 4 && yOf(-80) <= 96 && xOf(1) > 4 && xOf(99) < 96 && yOf(0) === 50)
})

test("a trail turns at every week, ends at the dot and does not start before the first week", () => {
  const points = [0, 10, 20, 30, 40].map((x, i) => ({ x, y: i % 2 ? 0 : 50 }))
  const ways = trail(points, 4, 2)
  assert.deepEqual(ways[0]![0], points[2])
  assert.deepEqual(ways.at(-1)!.at(-1), points[4])
  const passed = new Set(trail(points, 3.5, 2).flat().map((p) => p.x))
  assert.ok([15, 20, 30, 35].every((x) => passed.has(x)))
  for (const [i, way] of ways.entries()) if (i) assert.deepEqual(way[0], ways[i - 1]!.at(-1))
  assert.ok(trail(points, 1, 4).slice(0, 6).every((way) => way.length === 0) && trail(points, 1, 4)[7]!.length > 1)
})

/** Every plot size the page can have on screen, for the two sizes labels are placed for. */
const PLOTS = [{ width: 560, height: 420, small: false, seen: [560, 640, 720, 784, 900] }, { width: 311, height: 340, small: true, seen: [311, 343, 380, 420, 480, 556] }]

for (const key of ["KR", "US"] as const) {
  test(`${key}: names never cover each other or a dot, in any week, at any width`, () => {
    const year = rotationOf(key, market.as_of_by_market[key], market.industries.filter((i) => i.market === key), { weeks: sectors.weeks[key], all: sectors.all[key], industries: sectors.industries.filter((i) => i.market === key) })
    const tracks = year.rows.map((r) => ({ name: r.name, stocks: r.stocks, frames: framesOf(r, year.dates.length) }))
    for (let week = 0; week < year.dates.length; week++) {
      for (const { width, height, small, seen } of PLOTS) {
        const dots = tracks.flatMap(({ name, stocks, frames }): Dot[] => {
          const f = frames[week]
          return f ? [{ name, d: sizeOf(stocks, small), text: shortName(name), x: xOf(f.rs), y: yOf(f.change), weight: f.rs }] : []
        })
        const labels = placeLabels(dots, { width, height })
        assert.ok(labels.size >= 5, `${labels.size} names in week ${week}`)
        for (const w of seen) {
          const boxes = [...labels].map(([name, side]) => boxOf(dots.find((d) => d.name === name)!, side, w, height))
          boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => assert.ok(!hits(a, b), `${a.name} and ${b.name}, week ${week}, ${w}px`)))
          for (const box of boxes) for (const dot of dots) {
            if (dot.name === box.name) continue
            const r = dot.d / 2, x = (dot.x * w) / 100, y = (dot.y * height) / 100
            assert.ok(!hits(box, { l: x - r, r: x + r, t: y - r, b: y + r }), `${box.name} over ${dot.name}, week ${week}, ${w}px`)
          }
        }
      }
    }
  })
}

type Box = { l: number; r: number; t: number; b: number }
const hits = (a: Box, b: Box) => a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t
function boxOf(dot: Dot, side: Side, width: number, height: number): Box & { name: string } {
  const x = (dot.x * width) / 100, y = (dot.y * height) / 100, r = dot.d / 2, slant = r * 0.71 + 2
  const w = [...dot.text].reduce((sum, c) => sum + (c.charCodeAt(0) > 0x1100 ? 9.7 : 6), 0) // as the browser draws them
  const across = side.includes("right") ? 1 : side.includes("left") ? -1 : 0, down = side.includes("top") ? -1 : side.includes("bottom") ? 1 : 0
  const out = across && down ? slant : r + 4
  const l = across > 0 ? x + out : across < 0 ? x - out - w : x - w / 2, t = down > 0 ? y + out : down < 0 ? y - out - 14 : y - 7
  return { name: dot.name, l, r: l + w, t, b: t + 14 }
}
