import { readFile } from "node:fs/promises"
import path from "node:path"

import { ImageResponse } from "next/og"
import type { CSSProperties, ReactNode } from "react"

import { crowd } from "../calls.ts"
import type { Direction } from "../format.ts"
import type { Bar, Block, Card, Chart, Figure, Row } from "./card.ts"
import { roundSteps, timeSteps } from "./scale.ts"

let fonts: Promise<{ name: string; data: ArrayBuffer; weight: 400 | 700; style: "normal" }[]> | undefined
/**
 * Satori measures a text letter by letter but draws it with the font's kerning, so that a date leaves a gap behind it and
 * figures miss the edge they are set to. Without that table (GPOS) both are the same: its entry in the font's list of
 * tables, 16 bytes each from the twelfth on, gets a name that nothing looks for.
 */
function unkerned(font: Buffer): ArrayBuffer {
  const own = Uint8Array.from(font), names = Buffer.from(own.buffer)
  for (let at = 12; at < 12 + 16 * names.readUInt16BE(4); at += 16) if (names.toString("latin1", at, at + 4) === "GPOS") names.write("none", at, "latin1")
  return own.buffer
}
function loadFonts() {
  // Each file by its whole path: a path put together from parts takes the folder's 18 fonts along to the server.
  fonts ??= Promise.all([
    readFile(path.join(process.cwd(), "../../node_modules/pretendard/dist/public/static/Pretendard-Regular.otf")),
    readFile(path.join(process.cwd(), "../../node_modules/pretendard/dist/public/static/Pretendard-Bold.otf")),
  ])
    .then(([regular, bold]) => [
      { name: "Pretendard", data: unkerned(regular), weight: 400 as const, style: "normal" as const },
      { name: "Pretendard", data: unkerned(bold), weight: 700 as const, style: "normal" as const },
    ])
    .catch((error) => { fonts = undefined; throw error })
  return fonts
}

// Satori reads no CSS variables: the light theme of packages/ui/src/styles/globals.css in plain colours.
const THEME: Record<string, string> = {
  "--background": "#fbfaf7", "--foreground": "#11171d", "--muted-foreground": "#575e66", "--muted": "#f1f0ec", "--border": "#dfded8",
  "--highlight": "#fee5b3", "--highlight-foreground": "#5f3808", "--up": "#cc2827", "--down": "#1d60bc", "--chart-1": "#00897a", "--chart-3": "#6a4ce2", "--chart-muted": "#9a9fa5",
}
const c = (token: string) => THEME[token] ?? token
const INK = c("--foreground"), QUIET = c("--muted-foreground"), RULE = c("--border"), PAPER = c("--background")
const colorOf = (way: Direction | undefined) => (way === "up" ? c("--up") : way === "down" ? c("--down") : INK)

/** Telegram may shrink a picture until its longer side is 1,280: at this width the small print can still be read in one 1.7 times as high. */
const WIDTH = 1080, PAD = 44, ROOM = WIDTH - 2 * PAD
const SMALL = 25, BODY = 30

const flex = (style: CSSProperties = {}): CSSProperties => ({ display: "flex", ...style })
const column = (style: CSSProperties = {}): CSSProperties => flex({ flexDirection: "column", ...style })
const ONE_LINE: CSSProperties = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }

/** About how wide a line is. A box of a known width is laid out once, one that has to find its own again and again at every level above it. */
const widthOf = (text: string, size: number) => [...text].reduce((sum, letter) => sum + (letter >= "ㄱ" ? 0.89 : /[ .,:()]/.test(letter) ? 0.32 : /[%$+]/.test(letter) ? 0.9 : 0.65), 0.1) * size

/** Satori breaks a line inside Korean words and at the "&" of "S&P 500": every word is laid out on its own, and that name is one word. */
const words = (text: string, size: number, style: CSSProperties = {}) => (
  <div style={flex({ flexWrap: "wrap", columnGap: size * 0.25, fontSize: size, lineHeight: 1.42, ...style })}>
    {text.split(/ (?!500)/).map((word, i) => <span key={i} style={{ whiteSpace: "nowrap" }}>{word}</span>)}
  </div>
)
const stacked = (lines: string[], size: number, style: CSSProperties = {}, first: CSSProperties = {}) => (
  <div style={column(style)}>{lines.map((line, i) => <div key={i} style={flex()}>{words(line, size, i ? {} : first)}</div>)}</div>
)

function facts(list: (Figure & { label: string })[], inline: boolean) {
  const across = inline ? 3 : list.length === 5 ? 5 : 4, gap = inline ? 36 : 12, width = (ROOM - gap * (across - 1)) / across
  return (
    <div style={flex({ flexWrap: "wrap", columnGap: gap, rowGap: inline ? 0 : 20, marginTop: 24 })}>
      {list.map(({ label, text, way, note }) => inline ? (
        <div key={label} style={flex({ width, height: 52, alignItems: "center", justifyContent: "space-between", borderBottom: `1px solid ${RULE}`, fontSize: 26 })}>
          <span style={{ color: QUIET }}>{label}</span><span style={{ fontWeight: 700, color: colorOf(way) }}>{text}</span>
        </div>
      ) : (
        <div key={label} style={column({ width })}>
          <span style={{ fontSize: SMALL, color: QUIET, ...ONE_LINE }}>{label}</span>
          <span style={{ fontSize: 40, fontWeight: 700, lineHeight: 1.25, color: colorOf(way), ...ONE_LINE }}>{text}</span>
          {note && <span style={{ fontSize: SMALL - 1, color: QUIET, ...ONE_LINE }}>{note}</span>}
        </div>
      ))}
    </div>
  )
}

/** Cut to a width by hand: the "…" that Satori sets stands half behind the edge. */
function cut(text: string, size: number, width: number) {
  let kept = text
  while (kept && widthOf(kept === text ? text : `${kept}가`, size) > width) kept = kept.slice(0, -1)
  return kept === text ? text : `${kept.trimEnd()}…`
}

/** Each figure's column is as wide as its longest entry, and the names have the rest. The first figure leads where none has a colour. */
function table(title: string | undefined, heads: string[], rows: Row[], dense: boolean) {
  const plain = !rows.some((r) => r.figures.some((f) => f.way))
  const noted = !dense && rows.some((r) => r.note ?? r.figures.some((f) => f.note)), height = dense ? 50 : noted ? 92 : 66, size = dense ? 26 : BODY, small = SMALL - 1
  const gap = 40, width = dense ? (ROOM - gap) / 2 : ROOM, half = dense ? Math.ceil(rows.length / 2) : rows.length, apart = dense ? 14 : 28
  const widths = heads.slice(1).map((head, k) => apart + Math.max(widthOf(head, small), ...rows.map(({ figures }) => Math.max(widthOf(figures[k]?.text ?? "", size), noted ? widthOf(figures[k]?.note ?? "", small) : 0)))), rest = width - widths.reduce((sum, w) => sum + w, 0), room = rest + 0.6 * apart
  const part = (rows: Row[]) => (
    <div style={column({ width })}>
      <div style={flex({ width, height: 42, alignItems: "center", fontSize: small, color: QUIET, borderBottom: `2px solid ${INK}` })}>
        <span style={{ width: rest }}>{heads[0]}</span>{widths.map((w, k) => <div key={k} style={flex({ width: w, justifyContent: "flex-end" })}>{heads[k + 1]}</div>)}
      </div>
      {rows.map(({ name, note, figures }, i) => (
        <div key={i} style={flex({ width, height, alignItems: "center", borderBottom: i === rows.length - 1 ? "none" : `1px solid ${RULE}` })}>
          <div style={column({ width: rest })}>
            <span style={{ width: rest, fontSize: size, fontWeight: 700, whiteSpace: "nowrap" }}>{cut(name, size, room)}</span>
            {noted && note && <span style={{ width: rest, fontSize: small, color: QUIET, whiteSpace: "nowrap" }}>{cut(note, small, room)}</span>}
          </div>
          {widths.map((w, k) => (
            <div key={k} style={column({ width: w, alignItems: "flex-end" })}>
              <span style={{ fontSize: size, fontWeight: figures[k]?.way || (plain && k === 0) ? 700 : 400, color: colorOf(figures[k]?.way), whiteSpace: "nowrap" }}>{figures[k]?.text ?? ""}</span>
              {noted && figures[k]?.note && <span style={{ fontSize: small, color: QUIET, whiteSpace: "nowrap" }}>{figures[k].note}</span>}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
  return (
    <div style={column({ width: ROOM, marginTop: 26 })}>
      {title && <span style={{ fontSize: BODY, fontWeight: 700, marginBottom: 2 }}>{title}</span>}
      <div style={flex({ width: ROOM, columnGap: gap, alignItems: "flex-start" })}>{part(rows.slice(0, half))}{dense && part(rows.slice(half))}</div>
    </div>
  )
}

function bars(list: Bar[]) {
  const wide = (chance: number) => (chance / 100) * ROOM
  return (
    <div style={column({ marginTop: 10 })}>
      {list.map(({ name, color, at, most = at, value, note }) => (
        <div key={name} style={column({ marginTop: 24 })}>
          <div style={flex({ justifyContent: "space-between", alignItems: "baseline" })}><span style={{ fontSize: 32, fontWeight: 700 }}>{name}</span><span style={{ fontSize: 40, fontWeight: 700 }}>{value}</span></div>
          <div style={flex({ position: "relative", width: ROOM, height: 26, marginTop: 4, borderRadius: 6, background: c("--muted") })}>
            {most > at && <div style={flex({ position: "absolute", left: 0, width: wide(most), height: 26, borderRadius: 6, background: c(color), opacity: 0.25 })} />}
            <div style={flex({ position: "absolute", left: 0, width: Math.max(wide(at), 4), height: 26, borderRadius: 6, background: c(color) })} />
          </div>
          <div style={flex({ marginTop: 6 })}>{words(note, SMALL, { color: QUIET })}</div>
        </div>
      ))}
    </div>
  )
}

const PLOT = { width: ROOM - 112, height: 360 } // the rest of the width is the axis
const PILL = 30

/** Candles or lines over time with their values at the right, reports as small tags under their day and the entry into a portfolio as a flag above its own. */
function chart({ title, dates, lines, candles, reports = [], targets: expected = [], entries = [], write }: Chart) {
  const { width, height } = PLOT, step = width / dates.length, x = (i: number) => (i + 0.5) * step
  const seen = [...(candles ? [...candles.high, ...candles.low] : []), ...lines.flatMap((line) => line.values)].filter((v) => v !== null)
  let low = Math.min(...seen), high = Math.max(...seen)
  const reach = 0.6 * (high - low), targets = expected.filter((t) => t.price < high + reach && t.price > low - reach) // a target far away would flatten the price
  low = Math.min(low, ...targets.map((t) => t.price)); high = Math.max(high, ...targets.map((t) => t.price))
  const pad = 0.05 * (high - low || Math.abs(high) || 1), floor = Math.max(low - pad * (reports.length ? 2.6 : 1), candles ? 0 : -Infinity), top = high + pad * (entries.length ? 2.6 : 1)
  const y = (value: number) => height * (1 - (value - floor) / (top - floor)), at = (i: number, value: number) => `${x(i).toFixed(1)},${y(value).toFixed(1)}`
  const drawn = (values: (number | null)[]) => values.reduce<string>((d, value, i) => (value === null ? d : `${d}${i && values[i - 1] !== null && d ? "L" : "M"}${at(i, value)}`), "")
  const body = Math.max(1, step * 0.62), side = (up: boolean) => {
    const days = dates.flatMap((_, i) => (candles && candles.close[i]! >= candles.open[i]! === up ? [i] : []))
    return {
      wicks: days.map((i) => `M${at(i, candles!.high[i]!)}L${at(i, candles!.low[i]!)}`).join(""),
      bodies: days.map((i) => { const [a, b] = [y(candles!.open[i]!), y(candles!.close[i]!)], h = Math.max(1, Math.abs(a - b)); return `M${(x(i) - body / 2).toFixed(1)},${Math.min(a, b).toFixed(1)}h${body.toFixed(1)}v${h.toFixed(1)}h${(-body).toFixed(1)}z` }).join(""),
    }
  }
  const steps = roundSteps(floor, top, 5), digits = steps.some((value) => value % 1) ? 2 : 0, times = timeSteps(dates), zero = !candles && floor < 0 && top > 0
  const tags = crowd(reports.map((r) => x(r.at)), 96).map(([first, last]) => {
    const group = reports.slice(first, last + 1), middle = (x(group[0]!.at) + x(group.at(-1)!.at)) / 2, span = candles?.low.slice(Math.max(0, group[0]!.at - 9), group.at(-1)!.at + 10) ?? []
    return { text: group.length > 1 ? `${group.length}건` : group[0]!.name, x: middle, y: Math.min(y(Math.min(...span)) + 12, height - PILL - 2) }
  })
  const flags: { name: string; color: string; x: number; left: number; wide: number; top: number; to: number }[] = []
  for (const { at: i, name, color } of entries) {
    const wide = 18 + widthOf(name, 21), left = Math.min(Math.max(x(i) - wide / 2, 0), width - wide), under = candles?.high.slice(Math.max(0, Math.floor(left / step)), Math.ceil((left + wide) / step)) ?? []
    const above = Math.max(y(Math.max(...under)) - PILL - 14, 0), meets = flags.some((f) => left < f.left + f.wide && f.left < left + wide && Math.abs(f.top - above) < PILL)
    flags.push({ name, color, x: x(i), left, wide, top: !meets ? above : above >= PILL + 4 ? above - PILL - 4 : above + PILL + 4, to: y(candles?.high[i] ?? low) - 3 })
  }
  const said = (name: string, tag: boolean) => ({ name, color: "--highlight-foreground", dashed: true, last: null, tag })
  const legend = [...lines.map((line) => ({ ...line, tag: false })), ...(tags.length ? [said("학회 리포트", true)] : []), ...(targets.length ? [said("목표가", false)] : [])]
  return (
    <div style={column({ marginTop: 28 })}>
      <div style={flex({ flexWrap: "wrap", alignItems: "center", columnGap: 26, fontSize: 26 })}>
        <span style={{ fontWeight: 700 }}>{title}</span>
        {legend.map(({ name, color, dashed, last, tag }) => (
          <div key={name} style={flex({ alignItems: "center", columnGap: 9 })}>
            {tag ? <div style={flex({ width: 24, height: 18, borderRadius: 5, background: c("--highlight"), border: `1px solid ${c("--highlight-foreground")}` })} />
              : <svg width={30} height={6}><path d="M0,3H30" stroke={c(color)} strokeWidth={5} strokeDasharray={dashed ? "8 5" : undefined} /></svg>}
            <span style={{ color: QUIET }}>{name}</span>{last && <span style={{ fontWeight: 700, color: colorOf(last.way) }}>{last.text}</span>}
          </div>
        ))}
      </div>
      <div style={flex({ position: "relative", width: ROOM, height: height + 40, marginTop: 14 })}>
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ position: "absolute", left: 0, top: 0 }}>
          {steps.map((value) => <path key={value} d={`M0,${y(value).toFixed(1)}H${width}`} stroke={zero && value === 0 ? QUIET : RULE} strokeWidth={1.5} />)}
          {targets.map((t, i) => <path key={i} d={`M${x(t.from).toFixed(1)},${y(t.price).toFixed(1)}H${x(t.to).toFixed(1)}`} stroke={c("--highlight-foreground")} strokeWidth={2.5} strokeDasharray="9 7" />)}
          {candles && [true, false].map((up) => { const { wicks, bodies } = side(up), color = c(up ? "--up" : "--down"); return <g key={String(up)}><path d={wicks} stroke={color} strokeWidth={Math.max(1, step * 0.16)} /><path d={bodies} fill={color} /></g> })}
          {lines.map((line) => <path key={line.name} d={drawn(line.values)} fill="none" stroke={c(line.color)} strokeWidth={candles ? 3 : 4} strokeLinejoin="round" strokeDasharray={line.dashed ? "10 7" : undefined} />)}
          {flags.map((flag, i) => <path key={i} d={`M${flag.x.toFixed(1)},${flag.top + PILL}V${Math.max(flag.to, flag.top + PILL).toFixed(1)}`} stroke={c(flag.color)} strokeWidth={3} />)}
        </svg>
        {steps.filter((value) => !candles || Math.abs(y(value) - y(candles.close.at(-1)!)) > PILL + 2).map((value) => <span key={value} style={{ position: "absolute", left: width + 14, top: y(value) - 16, fontSize: SMALL - 1, lineHeight: "32px", color: QUIET }}>{write(value, digits)}</span>)}
        {candles && <div style={flex({ position: "absolute", left: width + 6, top: y(candles.close.at(-1)!) - PILL / 2, height: PILL, padding: "0 8px", alignItems: "center", borderRadius: 6, fontSize: SMALL - 1, fontWeight: 700, background: INK, color: PAPER })}>{candles.now}</div>}
        {times.map(({ at: i, text }) => <span key={i} style={{ position: "absolute", left: Math.min(x(i), width - 60), top: height + 6, fontSize: SMALL - 1, color: QUIET }}>{text}</span>)}
        {flags.map(({ name, color, left, wide, top }) => <div key={name} style={flex({ position: "absolute", left, top, width: wide, height: PILL, alignItems: "center", justifyContent: "center", borderRadius: 6, fontSize: 21, fontWeight: 700, background: c(color), color: PAPER })}>{name}</div>)}
        {tags.map((tag, i) => {
          const wide = 18 + widthOf(tag.text, 21)
          return <div key={i} style={flex({ position: "absolute", left: Math.min(Math.max(tag.x - wide / 2, 0), width - wide), top: tag.y, width: wide, height: PILL, alignItems: "center", justifyContent: "center", borderRadius: 6, fontSize: 21, fontWeight: 700, background: c("--highlight"), color: c("--highlight-foreground"), border: `1px solid ${c("--highlight-foreground")}` })}>{tag.text}</div>
        })}
      </div>
    </div>
  )
}

function drawn(block: Block): ReactNode {
  switch (block.kind) {
    case "part": return (
      <div style={flex({ justifyContent: "space-between", alignItems: "baseline", marginTop: 32, paddingTop: 22, borderTop: `3px solid ${INK}` })}>
        <span style={{ fontSize: 36, fontWeight: 700 }}>{block.title}</span>{block.state && <span style={{ fontSize: 34, fontWeight: 700, color: block.strong ? INK : QUIET }}>{block.state}</span>}
      </div>
    )
    case "todo": return stacked(block.lines, BODY, { width: ROOM, marginTop: 18, padding: "16px 24px", borderRadius: 14, background: c("--highlight"), color: c("--highlight-foreground") }, { fontWeight: 700 })
    case "text": return stacked(block.lines, block.tone === "quiet" ? SMALL : BODY, { marginTop: 16, ...(block.tone === "quiet" ? { color: QUIET } : block.tone === "strong" ? { fontWeight: 700 } : {}) })
    case "facts": return facts(block.facts, block.inline ?? false)
    case "table": return table(block.title, block.heads, block.rows, block.dense ?? false)
    case "bars": return bars(block.bars)
    case "chart": return chart(block.chart)
  }
}

/** The card as one picture for a phone. Its height is what the content needs. */
export async function drawCard({ title, sub, aside, blocks }: Card): Promise<Uint8Array> {
  const image = new ImageResponse(
    <div style={column({ width: WIDTH, padding: PAD, background: PAPER, color: INK, fontFamily: "Pretendard", fontSize: BODY })}>
      <div style={flex({ justifyContent: "space-between", alignItems: "flex-start", columnGap: 30 })}>
        <div style={column({ flexShrink: 1, flexGrow: 1, flexBasis: 0 })}>{words(title, 48, { fontWeight: 700, lineHeight: 1.25 })}<div style={flex({ marginTop: 6 })}>{words(sub, 27, { color: QUIET })}</div></div>
        {aside && (
          <div style={column({ alignItems: "flex-end", flexShrink: 0 })}>
            <span style={{ fontSize: 50, fontWeight: 700, lineHeight: 1.2, color: colorOf(aside.figure.way) }}>{aside.figure.text}</span>
            {aside.lines.map(({ text, way }) => <span key={text} style={{ fontSize: way ? 29 : SMALL, fontWeight: way ? 700 : 400, color: way ? colorOf(way) : QUIET }}>{text}</span>)}
          </div>
        )}
      </div>
      {blocks.map((block, i) => <div key={i} style={column({ width: ROOM })}>{drawn(block)}</div>)}
    </div>,
    // Without a height the picture is as high as what is in it; the type asks for a number.
    { width: WIDTH, height: undefined as unknown as number, fonts: await loadFonts() })
  return new Uint8Array(await image.arrayBuffer())
}
