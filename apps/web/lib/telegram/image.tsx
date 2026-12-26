import { readFile } from "node:fs/promises"
import path from "node:path"

import { ImageResponse } from "next/og"
import type { CSSProperties } from "react"

import type { Sheet } from "./orders.ts"

const flex = (style: CSSProperties = {}): CSSProperties => ({ display: "flex", ...style })
// Satori cannot read CSS variables: these mirror the light theme tokens in packages/ui/src/styles/globals.css.
const c = { background: "#fbfaf7", foreground: "#1d2430", muted: "#5f6673", border: "#e6e3dc" }
const FONT_DIR = path.join(process.cwd(), "../../node_modules/pretendard/dist/public/static")
let fonts: Promise<{ name: string; data: ArrayBuffer; weight: 400 | 700; style: "normal" }[]> | undefined
function loadFonts() {
  fonts ??= Promise.all([readFile(path.join(FONT_DIR, "Pretendard-Regular.otf")), readFile(path.join(FONT_DIR, "Pretendard-Bold.otf"))])
    .then(([regular, bold]) => [
      { name: "Pretendard", data: Uint8Array.from(regular).buffer, weight: 400 as const, style: "normal" as const },
      { name: "Pretendard", data: Uint8Array.from(bold).buffer, weight: 700 as const, style: "normal" as const },
    ])
    .catch((error) => { fonts = undefined; throw error })
  return fonts
}

const won = (v: number) => `${Math.round(v).toLocaleString("en-US")}원`
const WIDTH = 900, PAD = 32, ROW = 92, LEAD = 1.45, SPACE = 0.25
/** Satori would break a line at the "&" of "S&P 500": every word is laid out on its own, and that name is one word. */
const wordsOf = (text: string) => text.split(/ (?!500)/)

/** About how tall a text is, rather too much than too little: the picture's height has to be known before it is drawn. */
function tall(text: string, size: number): number {
  const room = WIDTH - 2 * PAD, wide = (word: string) => size * [...word].reduce((sum, c) => sum + (c >= "ㄱ" ? 0.88 : 0.62), 0)
  let lines = 1, left = room
  for (const word of wordsOf(text)) {
    if (wide(word) > left && left < room) { lines++; left = room }
    left -= wide(word) + size * SPACE
  }
  return Math.ceil(lines * size * LEAD)
}

/** The share counts as one picture, narrow enough to read on a phone without zooming. */
export async function renderSheet(sheet: Sheet): Promise<Uint8Array> {
  const texts = [...sheet.todo.map((text) => ({ text, size: 24 })), ...sheet.how.map((text) => ({ text, size: 21 })), { text: sheet.total, size: 22 }, ...sheet.notes.map((text) => ({ text, size: 19 }))]
  const height = 2 * PAD + 50 + 8 + 16 + 2 + sheet.rows.length * ROW + 16 + texts.reduce((sum, { text, size }) => sum + tall(text, size), 0)
  const line = (text: string, size: number, style: CSSProperties = {}) => (
    <div key={text} style={flex({ flexWrap: "wrap", columnGap: size * SPACE, fontSize: size, lineHeight: LEAD, ...style })}>{wordsOf(text).map((word, i) => <span key={i} style={{ whiteSpace: "nowrap" }}>{word}</span>)}</div>
  )
  const cell = (style: CSSProperties) => flex({ flexDirection: "column", alignItems: "flex-end", flexShrink: 0, ...style })
  const image = new ImageResponse(<div style={flex({ width: WIDTH, height, padding: PAD, flexDirection: "column", background: c.background, color: c.foreground, fontFamily: "Pretendard", fontSize: 26 })}>
    <div style={flex({ height: 50, marginBottom: 8, justifyContent: "space-between", alignItems: "baseline" })}><div style={flex({ fontSize: 34, fontWeight: 700 })}>{sheet.title}</div><div style={flex({ fontSize: 22, color: c.muted })}>{sheet.heading}</div></div>
    {sheet.todo.map((text) => line(text, 24, { fontWeight: 700 }))}
    {sheet.how.map((text) => line(text, 21))}
    <div style={flex({ marginTop: 16, flexDirection: "column", borderTop: `2px solid ${c.foreground}` })}>
      {sheet.rows.map((r) => <div key={r.id} style={flex({ height: ROW, alignItems: "center", borderBottom: `1px solid ${c.border}` })}>
        <div style={flex({ flexDirection: "column", width: 480, flexShrink: 0, overflow: "hidden" })}>
          <div style={flex({ fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden" })}>{r.name}</div>
          <div style={flex({ marginTop: 2, fontSize: 18, color: c.muted, whiteSpace: "nowrap", overflow: "hidden" })}>{r.note}</div>
        </div>
        <div style={cell({ width: 190 })}>
          <div style={flex({ fontSize: r.shares ? 34 : 20, fontWeight: 700, color: r.shares ? c.foreground : c.muted })}>{r.shares ? `${r.shares.toLocaleString("en-US")}주` : "1주 미만"}</div>
          <div style={flex({ fontSize: 18, color: c.muted })}>{r.shares ? won(r.cost_krw) : ""}</div>
        </div>
        <div style={cell({ width: 166 })}><div style={flex()}>{r.price}</div><div style={flex({ fontSize: 18, color: c.muted })}>종가</div></div>
      </div>)}
    </div>
    <div style={flex({ height: 16 })} />
    {line(sheet.total, 22)}
    {sheet.notes.map((text) => line(text, 19, { color: c.muted }))}
  </div>, { width: WIDTH, height, fonts: await loadFonts() })
  return new Uint8Array(await image.arrayBuffer())
}
