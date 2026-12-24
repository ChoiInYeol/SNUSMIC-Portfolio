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

/** The share counts as one picture, narrow enough to read on a phone without zooming. */
export async function renderSheet(sheet: Sheet): Promise<Uint8Array> {
  const width = 900, height = 224 + sheet.rows.length * 92 + 34 + sheet.notes.length * 32 + (sheet.waiting ? 36 : 0)
  const cell = (style: CSSProperties) => flex({ flexDirection: "column", alignItems: "flex-end", flexShrink: 0, ...style })
  const image = new ImageResponse(<div style={flex({ width, height, padding: 32, flexDirection: "column", background: c.background, color: c.foreground, fontFamily: "Pretendard", fontSize: 26 })}>
    <div style={flex({ justifyContent: "space-between", alignItems: "baseline" })}><div style={flex({ fontSize: 34, fontWeight: 700 })}>{sheet.title}</div><div style={flex({ fontSize: 22, color: c.muted })}>{sheet.heading}</div></div>
    <div style={flex({ marginTop: 6, height: 56, fontSize: 20, lineHeight: 1.4, color: c.muted, overflow: "hidden" })}>{sheet.how}</div>
    <div style={flex({ marginTop: 14, flexDirection: "column", borderTop: `2px solid ${c.foreground}` })}>
      {sheet.rows.map((r) => <div key={r.id} style={flex({ height: 92, alignItems: "center", borderBottom: `1px solid ${c.border}` })}>
        <div style={flex({ flexDirection: "column", width: 420, flexShrink: 0, overflow: "hidden" })}>
          <div style={flex({ fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden" })}>{r.name}</div>
          <div style={flex({ marginTop: 2, fontSize: 18, color: c.muted, whiteSpace: "nowrap", overflow: "hidden" })}>{r.note}</div>
        </div>
        <div style={cell({ width: 220 })}>
          <div style={flex({ fontSize: r.shares ? 34 : 20, fontWeight: 700, color: r.shares ? c.foreground : c.muted })}>{r.shares ? `${r.shares.toLocaleString("en-US")}주` : "1주 미만"}</div>
          <div style={flex({ fontSize: 18, color: c.muted })}>{r.shares ? won(r.cost_krw) : ""}</div>
        </div>
        <div style={cell({ width: 196 })}>{r.price}</div>
      </div>)}
    </div>
    <div style={flex({ marginTop: 16, fontSize: 20 })}>{sheet.total}</div>
    {sheet.notes.map((note) => <div key={note} style={flex({ marginTop: 6, fontSize: 18, color: c.muted })}>{note}</div>)}
    {sheet.waiting && <div style={flex({ marginTop: 8, fontSize: 19, whiteSpace: "nowrap", overflow: "hidden" })}>{sheet.waiting}</div>}
  </div>, { width, height, fonts: await loadFonts() })
  return new Uint8Array(await image.arrayBuffer())
}
