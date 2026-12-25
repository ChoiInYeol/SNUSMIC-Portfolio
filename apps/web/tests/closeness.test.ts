import assert from "node:assert/strict"
import test from "node:test"

import { differ, distances, lineage, place, radii, regions, turned, type Place } from "../lib/closeness.ts"
import { createSprings } from "../lib/springs.ts"

const away = (places: Place[], i: number, j: number) => Math.hypot(places[i]![0] - places[j]![0], places[i]![1] - places[j]![1])
/** Twelve steps from one end to the other, one more choice changed at each. */
const chain = Array.from({ length: 13 }, (_, i) => Array.from({ length: 12 }, (_, axis) => (axis < i ? 1 : 0)))
/** Two camps that differ in four choices and are equally mixed in three others. */
const camps = [0, 1].flatMap((camp) => Array.from({ length: 8 }, (_, i) => [camp, camp, camp, camp, i & 1, (i >> 1) & 1, (i >> 2) & 1]))

function ranks(values: number[]): number[] {
  const order = values.map((v, i) => [v, i] as const).sort((a, b) => a[0] - b[0]), out = new Array<number>(values.length)
  for (let i = 0; i < order.length;) {
    let end = i
    while (end < order.length && order[end]![0] === order[i]![0]) end++
    for (let k = i; k < end; k++) out[order[k]![1]] = (i + end - 1) / 2
    i = end
  }
  return out
}

/** How well the distances on the map keep the order of the real ones, over all pairs: 1 would be perfectly (Spearman's rank correlation). */
function agreement(far: number[][], places: Place[]): number {
  const real: number[] = [], drawn: number[] = []
  for (let i = 0; i < far.length; i++) for (let j = 0; j < i; j++) { real.push(far[i]![j]!); drawn.push(Math.hypot(places[i]![0] - places[j]![0], places[i]![1] - places[j]![1])) }
  const a = ranks(real), b = ranks(drawn), mean = (real.length - 1) / 2, da = a.map((v) => v - mean), db = b.map((v) => v - mean)
  const dot = (x: number[], y: number[]) => x.reduce((total, v, i) => total + v * y[i]!, 0)
  return dot(da, db) / Math.sqrt(dot(da, da) * dot(db, db))
}

test("the distance of two things is the number of choices they differ in", () => {
  assert.deepEqual(differ([0, 1, 2], [0, 2, 1]), [1, 2])
  assert.deepEqual(distances([[0, 0], [0, 1], [1, 1]]), [[0, 1, 2], [1, 0, 1], [2, 1, 0]])
})

test("a map of a chain is a line with one unit from step to step", () => {
  const far = distances(chain), places = place(far)
  assert.ok(agreement(far, places) > 0.99) // 0.994 is the most it can be, as many real distances are equal
  for (let i = 1; i < chain.length; i++) assert.ok(Math.abs(away(places, i - 1, i) - 1) < 0.05)
  assert.ok(Math.abs(away(places, 0, 12) - 12) < 0.3)
})

test("a map of many choices keeps the order of the distances for the most part, and is always the same", () => {
  const far = distances(camps), places = place(far), radius = radii(far)
  assert.ok(agreement(far, places) > 0.75) // each camp is a cube, which no plane can hold exactly
  assert.deepEqual(place(far), places)
  far.forEach((_, i) => far.forEach((_, j) => { if (j < i) assert.ok(away(places, i, j) > radius[i]! + radius[j]!) })) // none hides another
  assert.ok(agreement(far, places.map((_, i): Place => [Math.sin(i * 7), Math.cos(i * 11)])) < 0.3) // any other map would not
})

test("turning a map changes its bearing and no distance", () => {
  const far = distances(chain), places = place(far), up = chain.map((_, i) => i), side = chain.map((_, i) => (i % 2 ? 1 : 0))
  for (const right of [up, up.map((v) => -v)]) {
    const map = turned(places, right, side)
    assert.ok(right.indexOf(Math.max(...right)) === map.map((p) => p[0]).indexOf(Math.max(...map.map((p) => p[0]))))
    assert.ok(Math.abs(away(map, 2, 9) - away(places, 2, 9)) < 1e-9)
    for (const k of [0, 1] as const) assert.ok(Math.abs(Math.max(...map.map((p) => p[k])) + Math.min(...map.map((p) => p[k]))) < 1e-9) // around its middle
  }
})

test("the family tree joins each through the nearest that is already in it", () => {
  const far = distances(chain), tree = lineage(far, place(far), 4)
  assert.deepEqual(tree[4], { parent: null, depth: 0 })
  assert.deepEqual(tree.map((t) => t.parent), [1, 2, 3, 4, null, 4, 5, 6, 7, 8, 9, 10, 11])
  assert.deepEqual(tree.map((t) => t.depth), chain.map((_, i) => Math.abs(i - 4)))
})

test("a part of the map is named after what its things share, not after what is spread over it", () => {
  const found = regions(camps, place(distances(camps)))
  assert.deepEqual(found.map((r) => r.members), [[0, 1, 2, 3, 4, 5, 6, 7], [8, 9, 10, 11, 12, 13, 14, 15]]) // once each, though four choices say the same
  assert.ok(found.every((r) => r.axis < 4))
})

test("a pulled thing takes along what is like it, and all return to exactly where they were", () => {
  const far = distances(chain), home = place(far), springs = createSprings(home, far, radii(far))
  assert.equal(springs.run(20), false) // nothing moves until it is touched
  springs.y[6]! += 3
  springs.settle(6)
  const moved = home.map((p, i) => Math.hypot(springs.x[i]! - p[0], springs.y[i]! - p[1]))
  assert.ok(Math.abs(moved[6]! - 3) < 1e-9 && moved[5]! > moved[3]! && moved[3]! > moved[0]! && moved[5]! > 0.3)
  let frames = 0
  while (springs.run(1000 / 60)) frames++
  assert.ok(frames < 200)
  assert.deepEqual(home.map((_, i) => [springs.x[i], springs.y[i]]), home)
})
