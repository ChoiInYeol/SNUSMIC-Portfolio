import { date } from "@/lib/format"
import { SITE } from "@/lib/account-text"

import { ink } from "./canvas"
import { DASHES, textOf, valueOn } from "./series"
import type { PlotProps } from "./time-chart"
import type { Handle } from "./use-timeline"

type Plotted = ReturnType<Handle["picture"]>
type Drawn = Pick<PlotProps, "label" | "series" | "format" | "scale" | "timeline">

/** The plot with its name, days, legend and the site's address: a picture keeps none of the page around it. */
function compose({ canvas: plot, ratio: r }: Plotted, { label, series, format, scale, timeline: { dates, view } }: Drawn): HTMLCanvasElement {
  const edge = 20 * r, family = getComputedStyle(document.body).fontFamily
  const canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!
  const font = (size: number, weight = 400) => { pen.font = `${weight} ${size * r}px ${family}` }
  const entries = series.map((s) => {
    const value = valueOn(s, view.to, view.from, scale)
    return { ...s, text: value == null ? s.label : `${s.label} ${textOf(s, value, format, scale)}` }
  })

  // The legend wraps, and its height decides the picture's.
  font(12)
  const width = Math.max(plot.width, 480 * r), row = 20 * r, places: { x: number; y: number }[] = []
  let x = 0, y = 0
  for (const { text } of entries) {
    const wide = 24 * r + pen.measureText(text).width
    if (x && x + wide > width) { x = 0; y += row }
    places.push({ x, y })
    x += wide + 18 * r
  }
  const top = edge + 50 * r + y + row
  canvas.width = width + edge * 2
  canvas.height = top + plot.height + 28 * r + edge

  pen.fillStyle = ink("--background")
  pen.fillRect(0, 0, canvas.width, canvas.height)
  pen.textBaseline = "top"
  const write = (text: string, left: number, at: number, color: string) => { pen.fillStyle = ink(color); pen.fillText(text, left, at) }
  font(15, 600)
  write(label, edge, edge, "--foreground")
  font(12)
  write(`${date(dates[view.from])} ~ ${date(dates[view.to])}`, edge, edge + 23 * r, "--muted-foreground")
  entries.forEach((s, i) => {
    const left = edge + places[i]!.x, line = edge + 46 * r + places[i]!.y
    pen.strokeStyle = ink(s.color)
    pen.lineWidth = 2 * r
    pen.setLineDash(s.dash ? DASHES[s.dash].map((n) => n * r) : [])
    pen.beginPath()
    pen.moveTo(left, line + 7 * r)
    pen.lineTo(left + 16 * r, line + 7 * r)
    pen.stroke()
    write(s.text, left + 22 * r, line, "--foreground")
  })
  pen.drawImage(plot, edge, top)
  font(11)
  write(new URL(SITE).host, edge, top + plot.height + 14 * r, "--muted-foreground")
  return canvas
}

export async function sendPicture(plot: Plotted, drawn: Drawn): Promise<"copied" | "saved" | "shared"> {
  const blob = await new Promise<Blob>((done, fail) => compose(plot, drawn).toBlob((b) => (b ? done(b) : fail(new Error("no picture"))), "image/png"))
  const file = new File([blob], `${drawn.label}.png`, { type: "image/png" })
  if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [file] })) {
    await navigator.share({ files: [file] }).catch(() => {}) // cancelled: the sheet closes, nothing to add
    return "shared"
  }
  try {
    await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })])
    return "copied"
  } catch {
    const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: file.name })
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
    return "saved"
  }
}
