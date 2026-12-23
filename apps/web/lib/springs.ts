import type { Place } from "./closeness.ts"

const STEP = 1000 / 120 // ms
const REACH = 3 // choices apart up to which two things pull at each other
const PULL = 0.016, HOME = 0.0032, KEPT = 0.9, STILL = 0.0004

/**
 * Every thing hangs on its own place and on those up to three choices away, the tighter the closer: pull one, and what is
 * like it comes along. Left alone, all return to the places that show their distances.
 */
export function createSprings(home: Place[], far: number[][], radius: number[]) {
  const n = home.length, x = Float64Array.from(home, (p) => p[0]), y = Float64Array.from(home, (p) => p[1]), vx = new Float64Array(n), vy = new Float64Array(n)
  const ties = far.flatMap((row, a) => row.flatMap((d, b) => (b < a && d <= REACH ? [{ a, b, rest: Math.hypot(home[a]![0] - home[b]![0], home[a]![1] - home[b]![1]), pull: PULL / d ** 2 }] : [])))
  let carry = 0

  /** Moves on by one step; false once all are back and at rest. */
  function step(held: number | null): boolean {
    for (let i = 0; i < n; i++) { vx[i]! += HOME * (home[i]![0] - x[i]!); vy[i]! += HOME * (home[i]![1] - y[i]!) }
    for (const { a, b, rest, pull } of ties) {
      const dx = x[b]! - x[a]!, dy = y[b]! - y[a]!, length = Math.hypot(dx, dy) || 1e-6, force = (pull * (length - rest)) / length
      vx[a]! += force * dx; vy[a]! += force * dy; vx[b]! -= force * dx; vy[b]! -= force * dy
    }
    for (let i = 0; i < n; i++) for (let j = 0; j < i; j++) {
      const dx = x[i]! - x[j]!, dy = y[i]! - y[j]!, room = radius[i]! + radius[j]! + 0.05
      if (Math.abs(dx) >= room || Math.abs(dy) >= room) continue
      const length = Math.hypot(dx, dy) || 1e-6, push = (0.12 * Math.max(0, room - length)) / length
      vx[i]! += push * dx; vy[i]! += push * dy; vx[j]! -= push * dx; vy[j]! -= push * dy
    }
    let most = 0
    for (let i = 0; i < n; i++) {
      if (i === held) { vx[i] = vy[i] = 0; continue }
      vx[i]! *= KEPT; vy[i]! *= KEPT; x[i]! += vx[i]!; y[i]! += vy[i]!
      most = Math.max(most, Math.abs(vx[i]!) + Math.abs(vy[i]!) + (held === null ? HOME * (Math.abs(home[i]![0] - x[i]!) + Math.abs(home[i]![1] - y[i]!)) : 0))
    }
    if (most > STILL || held !== null) return most > STILL
    home.forEach((p, i) => { x[i] = p[0]; y[i] = p[1]; vx[i] = vy[i] = 0 })
    return false
  }

  return {
    x, y, vx, vy, ties,
    /** Moves on by `ms`, with one of them held where it is; false once nothing moves any more. */
    run(ms: number, held: number | null = null): boolean {
      let moving = true
      for (carry = Math.min(carry + ms, 50); carry >= STEP; carry -= STEP) moving = step(held)
      return moving
    },
    /** All the way at once, for readers who want no motion. */
    settle(held: number | null = null) {
      for (let k = 0; k < 900 && step(held); k++);
      vx.fill(0); vy.fill(0)
    },
  }
}
