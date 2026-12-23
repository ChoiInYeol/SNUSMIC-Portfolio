import { DOUBLED, GOLD, RESULTS, TEN, UNPRICED, type Places } from "@/lib/wall"

/**
 * Motion on the wall. A thousand elements moving at once fall to 62 ms a frame on a phone six times slower than a
 * desktop; the same squares drawn on a canvas stay at 8 ms. So the squares hide while a canvas draws their way, and
 * are back when it ends. At rest nothing runs and the canvas holds no memory.
 */
export type Scene = Places & { looks: string; lit: Uint8Array | null; size: number }
export const DIM = 0.14 // how much of a square shows when the filters leave it out

const HALO = 22 // px a square's light may reach past its edge
const LIGHT = 150 // px around the pointer that catch its light
const ROUND = 0.27 // of a square's side
const lookAt = (scene: Scene, at: number) => scene.looks.charCodeAt(at) - 48
const shown = (scene: Scene, at: number) => (scene.lit && !scene.lit[at] ? DIM : 1)
const glide = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (2 - 2 * t) ** 3 / 2)

/** One result as globals.css draws it. */
function sprite(look: number, size: number, ratio: number, token: (name: string) => string): HTMLCanvasElement {
  const canvas = document.createElement("canvas"), g = canvas.getContext("2d")!
  canvas.width = canvas.height = Math.ceil((size + 2 * HALO) * ratio)
  g.scale(ratio, ratio)
  g.translate(HALO, HALO)
  const name = RESULTS[look]!.fill, color = token(name)
  g.beginPath()
  g.roundRect(0, 0, size, size, size * ROUND)
  if (look === UNPRICED) {
    g.strokeStyle = color
    g.stroke()
    return canvas
  }
  let fill: CanvasGradient | string = color
  if (look === GOLD) {
    fill = g.createLinearGradient(0, 0, size, size)
    for (const [stop, part] of [[0, "-hi"], [0.42, ""], [0.8, "-lo"], [1, ""]] as const) fill.addColorStop(stop, token(name + part))
  } else if (look === TEN) {
    fill = g.createRadialGradient(size / 2, size * 0.45, size * 0.12, size / 2, size * 0.45, size * 0.6)
    fill.addColorStop(0, token(`${name}-hi`))
    fill.addColorStop(1, color)
  }
  if (look >= DOUBLED) {
    g.shadowColor = color
    g.shadowBlur = (look === TEN ? 18 : 9) * ratio
  }
  g.fillStyle = fill
  g.fill()
  return canvas
}

/** A soft white spot, the light that gold throws back. */
function spot(size: number, ratio: number): HTMLCanvasElement {
  const canvas = document.createElement("canvas"), g = canvas.getContext("2d")!, half = (size * ratio) / 2
  canvas.width = canvas.height = Math.ceil(size * ratio)
  const fill = g.createRadialGradient(half, half, 0, half, half, half)
  fill.addColorStop(0, "rgb(255 255 255 / 1)")
  fill.addColorStop(0.25, "rgb(255 246 214 / 0.6)")
  fill.addColorStop(1, "rgb(255 214 120 / 0)")
  g.fillStyle = fill
  g.fillRect(0, 0, canvas.width, canvas.height)
  return canvas
}

export function createMotion(canvas: HTMLCanvasElement) {
  const g = canvas.getContext("2d")!, grid = canvas.parentElement!
  const token = (name: string) => getComputedStyle(canvas).getPropertyValue(`--${name}`)
  let frame = 0, ratio = 1, busy = false
  let here: Places | null = null // where the squares are in mid-flight, should another flight begin

  function open(left: number, top: number, width: number, height: number) {
    ratio = Math.min(devicePixelRatio, 2)
    canvas.width = Math.ceil(width * ratio)
    canvas.height = Math.ceil(height * ratio)
    canvas.style.cssText = `width:${width}px;height:${height}px;transform:translate(${left}px,${top}px)`
  }
  function end() {
    cancelAnimationFrame(frame)
    busy = false
    here = null
    canvas.getAnimations().forEach((a) => a.cancel())
    canvas.width = canvas.height = 0
    grid.removeAttribute("data-moving")
  }
  function run(ms: number, draw: (t: number) => void, done: () => void) {
    cancelAnimationFrame(frame)
    const began = performance.now()
    const next = (now: number) => {
      const t = Math.min(1, Math.max(0, now - began) / ms)
      draw(t * ms)
      if (t < 1) frame = requestAnimationFrame(next)
      else done()
    }
    next(began)
  }

  /** From one state of the wall to another: squares fly to a new place, change temperature in order of publication, or dim. */
  function fly(from: Scene, to: Scene) {
    const n = to.x.length, start = here ?? from
    const moved = to.x.some((x, at) => x !== start.x[at] || to.y[at] !== start.y[at])
    const heated = from.looks !== to.looks
    const each = moved ? 620 : heated ? 380 : 220, spread = moved ? 260 : heated ? 560 : 0
    const bottom = Math.max(...to.y, ...start.y) + to.size
    end()
    busy = true
    open(-HALO, -HALO, grid.clientWidth + 2 * HALO, bottom + 2 * HALO)
    g.setTransform(ratio, 0, 0, ratio, HALO * ratio, HALO * ratio)
    const sprites = RESULTS.map((_, look) => sprite(look, to.size, ratio, token)), side = to.size + 2 * HALO
    const order = Array.from({ length: n }, (_, at) => at).sort((a, b) => lookAt(to, a) - lookAt(to, b)) // gold flies on top
    const now = { x: Float32Array.from(start.x), y: Float32Array.from(start.y) }
    here = now
    const put = (look: number, at: number, alpha: number, grow = 0) => {
      g.globalAlpha = alpha
      const more = side * grow
      g.drawImage(sprites[look]!, now.x[at]! - HALO - more / 2, now.y[at]! - HALO - more / 2, side + more, side + more)
    }
    grid.setAttribute("data-moving", "")
    run(each + spread, (ms) => {
      g.clearRect(-HALO, -HALO, grid.clientWidth + 2 * HALO, bottom + 2 * HALO)
      for (const at of order) {
        const wait = moved ? (to.y[at]! / bottom) * spread : (at / n) * spread
        const t = Math.min(1, Math.max(0, (ms - wait) / each)), e = glide(t)
        now.x[at] = start.x[at]! + (to.x[at]! - start.x[at]!) * e
        now.y[at] = start.y[at]! + (to.y[at]! - start.y[at]!) * e
        const alpha = shown(from, at) + (shown(to, at) - shown(from, at)) * t
        const a = lookAt(from, at), b = lookAt(to, at)
        if (a === b) { put(b, at, alpha); continue }
        // The old colour stays whole under the new one: two halves would let the dark through. Only its glow has to fade.
        if (t < 1) put(a, at, a >= DOUBLED && a !== UNPRICED ? alpha * (1 - t) : alpha)
        if (t > 0) put(b, at, alpha * t, b > a && b >= DOUBLED ? 0.18 * Math.sin(Math.PI * t) : 0)
      }
    }, () => {
      grid.removeAttribute("data-moving")
      busy = false
      here = null
      canvas.animate({ opacity: [1, 0] }, 140).finished.then(end, () => {})
    })
  }

  const shine = [0.3, 0.8, 1] // of doubled, gold and tenbagger squares
  const bright = (scene: Scene) => Array.from({ length: scene.x.length }, (_, at) => at).filter((at) => lookAt(scene, at) >= DOUBLED && lookAt(scene, at) !== UNPRICED && shown(scene, at) === 1)

  /** Light passes over the wall once. Only what doubled throws it back. */
  function sweep(scene: Scene) {
    if (busy) return
    const rare = bright(scene), width = grid.clientWidth, height = Math.max(...scene.y) + scene.size
    const side = scene.size * 3.4, reach = width + height / 2
    busy = true
    open(-HALO, -HALO, width + 2 * HALO, height + 2 * HALO)
    g.setTransform(ratio, 0, 0, ratio, HALO * ratio, HALO * ratio)
    g.globalCompositeOperation = "lighter"
    const light = spot(side, ratio)
    run(1700, (ms) => {
      g.clearRect(-HALO, -HALO, width + 2 * HALO, height + 2 * HALO)
      const front = -0.12 + (1.24 * ms) / 1700
      for (const at of rare) {
        const off = ((scene.x[at]! + scene.y[at]! / 2) / reach - front) / 0.055
        const power = Math.exp(-off * off) * shine[lookAt(scene, at) - DOUBLED]!
        if (power < 0.02) continue
        g.globalAlpha = power
        g.drawImage(light, scene.x[at]! + scene.size / 2 - side / 2, scene.y[at]! + scene.size / 2 - side / 2, side, side)
      }
    }, end)
  }

  let glow: HTMLCanvasElement | null = null
  /** The pointer is a lamp: gold near it glints on the side it comes from. Null puts it out. */
  function lamp(scene: Scene, point: { x: number; y: number } | null) {
    if (busy) return
    cancelAnimationFrame(frame)
    if (!point) return end()
    frame = requestAnimationFrame(() => {
      if (!canvas.width) open(0, 0, 2 * LIGHT, 2 * LIGHT)
      glow ??= spot(scene.size * 2, ratio)
      canvas.style.transform = `translate(${point.x - LIGHT}px,${point.y - LIGHT}px)`
      g.setTransform(ratio, 0, 0, ratio, (LIGHT - point.x) * ratio, (LIGHT - point.y) * ratio)
      g.globalCompositeOperation = "source-over"
      g.clearRect(point.x - LIGHT, point.y - LIGHT, 2 * LIGHT, 2 * LIGHT)
      const { size } = scene
      for (let at = 0; at < scene.x.length; at++) {
        const look = lookAt(scene, at)
        if (look < DOUBLED || look === UNPRICED || shown(scene, at) < 1) continue
        const dx = point.x - scene.x[at]! - size / 2, dy = point.y - scene.y[at]! - size / 2, far = Math.hypot(dx, dy)
        if (far > LIGHT - size) continue
        const lean = Math.min(1, far / size) * size * 0.4
        g.save()
        g.beginPath()
        g.roundRect(scene.x[at]!, scene.y[at]!, size, size, size * ROUND)
        g.clip()
        g.globalAlpha = (1 - far / LIGHT) * shine[look - DOUBLED]!
        g.drawImage(glow, scene.x[at]! + size / 2 + (far ? dx / far : 0) * lean - size, scene.y[at]! + size / 2 + (far ? dy / far : 0) * lean - size, size * 2, size * 2)
        g.restore()
      }
    })
  }

  return { fly, sweep, lamp, end, flying: () => busy }
}
export type Motion = ReturnType<typeof createMotion>
