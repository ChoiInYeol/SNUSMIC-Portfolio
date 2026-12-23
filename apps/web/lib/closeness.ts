/**
 * A map of things described by the same list of choices: the more choices two of them differ in, the further apart they
 * stand, one unit for each. No chance is involved, so the same data always gives the same map.
 */
export type Place = [x: number, y: number]

/** The choices two things differ in. */
export const differ = (a: number[], b: number[]) => a.flatMap((choice, i) => (choice === b[i] ? [] : [i]))
export const distances = (things: number[][]) => things.map((a) => things.map((b) => differ(a, b).length))
/** How large each is drawn: the more others are one choice away, the larger. */
export const radii = (far: number[][]) => far.map((row) => 0.07 + 0.045 * Math.sqrt(row.filter((d) => d === 1).length))

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)
const dot = (a: number[], b: number[]) => a.reduce((total, v, i) => total + v * b[i]!, 0)

/** The two directions in which the things differ most (classical scaling): a good start for the search below. */
function begin(far: number[][]): Place[] {
  const n = far.length, squares = far.map((row) => row.map((d) => d * d)), means = squares.map((row) => sum(row) / n), all = sum(means) / n
  const inner = squares.map((row, i) => row.map((d, j) => (means[i]! + means[j]! - all - d) / 2))
  const axes: number[][] = []
  for (let k = 0; k < 2; k++) {
    let axis = far.map((_, i) => Math.sin(i + 1 + k)), length = 0
    for (let round = 0; round < 300; round++) {
      let next = inner.map((row) => dot(row, axis))
      for (const other of axes) { const share = dot(next, other) / (dot(other, other) || 1); next = next.map((v, i) => v - share * other[i]!) }
      length = Math.sqrt(dot(next, next))
      axis = next.map((v) => v / (length || 1))
    }
    axes.push(axis.map((v) => v * Math.sqrt(length)))
  }
  // A hair apart, so that things alike in both directions can still part.
  return far.map((_, i) => [axes[0]![i]! + 1e-4 * Math.sin(i), axes[1]![i]! + 1e-4 * Math.cos(i)])
}

/**
 * Every thing moves to where its distances ask for, again and again, until they fit as well as a plane allows (stress
 * majorisation). Near ones weigh more: with d^-1.75 the order of the distances is kept nearly as well as at best, and no
 * link has to cross the map. Things keep at least their two radii and a little more between them.
 */
export function place(far: number[][], radius: number[] = radii(far)): Place[] {
  const places = begin(far), n = places.length
  const weights = far.map((row) => row.map((d) => (d ? d ** -1.75 : 0)))
  for (let round = 0; round < 400; round++) {
    for (let i = 0; i < n; i++) {
      const [x, y] = places[i]!
      let right = 0, down = 0, total = 0
      for (let j = 0; j < n; j++) {
        if (i === j) continue
        const [ox, oy] = places[j]!, w = weights[i]![j]!, stretch = far[i]![j]! / (Math.hypot(x - ox, y - oy) || 1e-6)
        right += w * (ox + (x - ox) * stretch); down += w * (oy + (y - oy) * stretch); total += w
      }
      if (total) places[i] = [right / total, down / total]
    }
  }
  for (let round = 0; round < 60; round++) {
    for (let i = 0; i < n; i++) for (let j = 0; j < i; j++) {
      const [x, y] = places[i]!, [ox, oy] = places[j]!, away = Math.hypot(x - ox, y - oy) || 1e-6, short = radius[i]! + radius[j]! + 0.06 - away
      if (short <= 0) continue
      const push = short / 2 / away
      places[i] = [x + (x - ox) * push, y + (y - oy) * push]; places[j] = [ox - (x - ox) * push, oy - (y - oy) * push]
    }
  }
  return places
}

/** The way, as a unit vector, in which `values` rise most over the map. */
function rise(places: Place[], values: number[]): Place {
  const n = places.length, mx = sum(places.map((p) => p[0])) / n, my = sum(places.map((p) => p[1])) / n, mv = sum(values) / n
  let xx = 0, xy = 0, yy = 0, xv = 0, yv = 0
  places.forEach(([x, y], i) => { const a = x - mx, b = y - my, v = values[i]! - mv; xx += a * a; xy += a * b; yy += b * b; xv += a * v; yv += b * v })
  const det = xx * yy - xy * xy || 1, right = (xv * yy - yv * xy) / det, down = (yv * xx - xv * xy) / det, length = Math.hypot(right, down) || 1
  return [right / length, down / length]
}

/** The same map turned so that `right` rises to the right, mirrored so that `down` rises downwards, and with its middle at 0, 0: distances say nothing about a bearing, and a map should not turn overnight. */
export function turned(places: Place[], right: number[], down: number[]): Place[] {
  const [c, s] = rise(places, right), spun = places.map(([x, y]): Place => [x * c + y * s, y * c - x * s]), way = rise(spun, down)[1] < 0 ? -1 : 1
  const middle = (all: number[]) => (Math.min(...all) + Math.max(...all)) / 2, mx = middle(spun.map((p) => p[0])), my = middle(spun.map((p) => p[1]))
  return spun.map(([x, y]) => [x - mx, way * (y - my)])
}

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
export function agreement(far: number[][], places: Place[]): number {
  const real: number[] = [], drawn: number[] = []
  for (let i = 0; i < far.length; i++) for (let j = 0; j < i; j++) { real.push(far[i]![j]!); drawn.push(Math.hypot(places[i]![0] - places[j]![0], places[i]![1] - places[j]![1])) }
  const a = ranks(real), b = ranks(drawn), mean = (real.length - 1) / 2, da = a.map((v) => v - mean), db = b.map((v) => v - mean)
  return dot(da, db) / Math.sqrt(dot(da, da) * dot(db, db))
}

/**
 * A family tree from `root`: each joins through the nearest one that is already in it, of several the nearest on the map.
 * Says for each whom it came from, and in how many steps from the root.
 */
export function lineage(far: number[][], places: Place[], root: number): { parent: number | null; depth: number }[] {
  const cost = (a: number, b: number) => far[a]![b]! + Math.hypot(places[a]![0] - places[b]![0], places[a]![1] - places[b]![1]) / 1000
  const tree = far.map((): { parent: number | null; depth: number } | null => null), best = far.map((_, i) => cost(root, i)), from = far.map(() => root)
  tree[root] = { parent: null, depth: 0 }
  for (let round = 1; round < far.length; round++) {
    let next = -1
    best.forEach((c, i) => { if (!tree[i] && (next < 0 || c < best[next]!)) next = i })
    tree[next] = { parent: from[next]!, depth: tree[from[next]!]!.depth + 1 }
    far.forEach((_, i) => { if (!tree[i] && cost(next, i) < best[i]!) { best[i] = cost(next, i); from[i] = next } })
  }
  return tree.map((t) => t!)
}

export type Region = { axis: number; value: number; members: number[] }

/**
 * The choices that hold a part of the map together: the six nearest things share them far more often than chance would
 * have it. Of two that cover much the same part only the clearer one stays.
 */
export function regions(things: number[][], places: Place[], most = 6): Region[] {
  const n = things.length
  const near = places.map(([x, y], i) => places.map(([ox, oy], j) => [i === j ? Infinity : Math.hypot(x - ox, y - oy), j] as const).sort((a, b) => a[0] - b[0]).slice(0, 6).map((p) => p[1]))
  const found = (things[0] ?? []).flatMap((_, axis) => [...new Set(things.map((t) => t[axis]!))].flatMap((value) => {
    const members = things.flatMap((t, i) => (t[axis] === value ? [i] : [])), chance = (members.length - 1) / (n - 1)
    if (members.length < n * 0.1 || members.length > n * 0.5) return []
    const own = sum(members.map((i) => near[i]!.filter((j) => things[j]![axis] === value).length / near[i]!.length)) / members.length
    return [{ axis, value, members, lift: (own - chance) / (1 - chance) }]
  })).filter((r) => r.lift >= 0.6).sort((a, b) => b.lift - a.lift)
  const kept: Region[] = []
  for (const { axis, value, members } of found) {
    const own = new Set(members)
    if (kept.length < most && kept.every((k) => { const both = k.members.filter((i) => own.has(i)).length; return both / (k.members.length + members.length - both) < 0.45 })) kept.push({ axis, value, members })
  }
  return kept
}
