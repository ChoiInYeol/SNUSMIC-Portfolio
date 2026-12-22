import { readFile } from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { ImageResponse } from "next/og";
import type { CSSProperties } from "react";
import type { Sheet } from "./orders.ts";
import { commandTable, ledgerSummary, ledgerUrl, type Book, type LedgerCommand } from "./ledger.ts";

export type LedgerImage = { png: Uint8Array; title: string; page: number; pages: number };
const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
const flex = (style: CSSProperties = {}): CSSProperties => ({ display: "flex", ...style });
// Satori cannot read CSS variables: these mirror the light theme tokens in packages/ui/src/styles/globals.css.
const c = { background: "#fbfaf7", foreground: "#1d2430", muted: "#5f6673", border: "#e6e3dc", up: "#c8312f", down: "#2457b8" }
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

export function ledgerCaption(command: LedgerCommand, doc: Book, date = today()): string {
  const stale = (Date.parse(date) - Date.parse(doc.as_of)) / 86_400_000 > 3;
  return `${commandTable(command, doc).title}${stale ? `\n⚠️ ${doc.as_of} 자료` : ""}\n${ledgerUrl()}`;
}

// Only rasterization lives here. Column definitions and values are shared with the web ledger.
const cache = new Map<string, Promise<LedgerImage[]>>();
export function renderLedgerImages(command: LedgerCommand, doc: Book, date = today()): Promise<LedgerImage[]> {
  const key = createHash("sha256").update(JSON.stringify([command, doc, date])).digest("hex");
  const saved = cache.get(key);
  if (saved) return saved;
  const task = (async () => {
    const fonts = await loadFonts();
    const table = commandTable(command, doc), limit = 24, pages = Math.max(1, Math.ceil(table.rows.length / limit));
    const width = table.columns.reduce((sum, column) => sum + column.width, 0) + 40;
    const result: LedgerImage[] = [];
    for (let page = 0; page < pages; page++) {
      const rows = table.rows.slice(page * limit, (page + 1) * limit);
      const height = 184 + Math.max(1, rows.length) * 42;
      const image = new ImageResponse(<div style={flex({ width, height, padding: 20, flexDirection: "column", background: c.background, color: c.foreground, fontFamily: "Pretendard", fontSize: 22, fontVariantNumeric: "tabular-nums" })}>
        <div style={flex({ justifyContent: "space-between", marginBottom: 10 })}><div style={flex({ fontSize: 28, fontWeight: 700 })}>{table.title}</div><div style={flex()}>{pages > 1 ? `${page + 1}/${pages}` : ""}</div></div>
        <div style={flex({ color: c.muted, fontSize: 18, marginBottom: 16 })}>{ledgerSummary(doc)}</div>
        <div style={flex({ flexDirection: "column", borderTop: `2px solid ${c.foreground}` })}>
          <div style={flex({ height: 38, borderBottom: `1px solid ${c.foreground}` })}>{table.columns.map((column) => <div key={column.label} style={flex({ width: column.width, flexShrink: 0, padding: "6px 8px", justifyContent: column.numeric ? "flex-end" : "flex-start", fontSize: 21, fontWeight: 700 })}>{column.label}</div>)}</div>
          {rows.length ? rows.map((row) => <div key={row.id} style={flex({ height: 42, borderBottom: `1px solid ${c.border}` })}>{row.cells.map((cell, index) => <div key={index} style={flex({ width: table.columns[index]?.width, flexShrink: 0, padding: "8px", justifyContent: table.columns[index]?.numeric ? "flex-end" : "flex-start", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", color: cell.pnl === undefined || cell.pnl === 0 ? c.foreground : cell.pnl > 0 ? c.up : c.down })}>{cell.text}</div>)}</div>) : <div style={flex({ height: 42, padding: 8 })}>{table.empty}</div>}
        </div>
        <div style={flex({ marginTop: 14, fontSize: 18, color: c.muted })}>백테스트 모델, 실계좌 아님</div>
      </div>, { width, height, fonts });
      const png = new Uint8Array(await image.arrayBuffer());
      if (png.length > 10 * 1024 * 1024) throw new Error("Ledger image exceeds Telegram size limit");
      result.push({ png, title: table.title, page: page + 1, pages });
    }
    return result;
  })().catch((error) => { cache.delete(key); throw error; });
  if (cache.size >= 8) cache.delete(cache.keys().next().value!);
  cache.set(key, task);
  return task;
}

const won = (v: number) => `${Math.round(v).toLocaleString("en-US")}원`

/** Order sheets, one picture each, narrow enough to read on a phone without zooming. */
export async function renderSheets(sheets: Sheet[], heading: string): Promise<LedgerImage[]> {
  const fonts = await loadFonts(), width = 900
  return Promise.all(sheets.map(async (sheet, index) => {
    const height = 160 + Math.max(1, sheet.rows.length) * 92 + (sheet.rows.length ? 82 : 0) + (sheet.proof ? 32 : 0) + (sheet.record ? 32 : 0) + (sheet.waiting ? 34 : 0)
    const cell = (style: CSSProperties) => flex({ flexDirection: "column", alignItems: "flex-end", flexShrink: 0, ...style })
    const image = new ImageResponse(<div style={flex({ width, height, padding: 32, flexDirection: "column", background: c.background, color: c.foreground, fontFamily: "Pretendard", fontSize: 26 })}>
      <div style={flex({ justifyContent: "space-between", alignItems: "baseline" })}><div style={flex({ fontSize: 34, fontWeight: 700 })}>{sheet.title}</div><div style={flex({ fontSize: 22, color: c.muted })}>{heading}</div></div>
      <div style={flex({ marginTop: 6, fontSize: 20, color: c.muted })}>{sheet.how}</div>
      <div style={flex({ marginTop: 16, flexDirection: "column", borderTop: `2px solid ${c.foreground}` })}>
        {sheet.rows.length ? sheet.rows.map((r) => <div key={r.id} style={flex({ height: 92, alignItems: "center", borderBottom: `1px solid ${c.border}` })}>
          <div style={flex({ flexDirection: "column", width: 400, flexShrink: 0, overflow: "hidden" })}>
            <div style={flex({ alignItems: "center" })}><div style={flex({ fontWeight: 700, maxWidth: r.held ? 320 : 390, whiteSpace: "nowrap", overflow: "hidden" })}>{r.name}</div>{r.held && <div style={flex({ marginLeft: 10, padding: "2px 8px", fontSize: 17, background: c.border, borderRadius: 4 })}>모델 보유</div>}</div>
            <div style={flex({ marginTop: 2, fontSize: 18, color: c.muted, whiteSpace: "nowrap", overflow: "hidden" })}>{r.note}</div>
          </div>
          <div style={cell({ width: 220 })}>
            <div style={flex({ fontSize: r.shares ? 34 : 20, fontWeight: 700, color: r.shares ? c.foreground : c.muted })}>{r.shares ? `${r.shares.toLocaleString("en-US")}주` : "1주 미만"}</div>
            <div style={flex({ fontSize: 18, color: c.muted })}>{r.shares ? won(r.cost_krw) : ""}</div>
          </div>
          <div style={cell({ width: 216 })}><div style={flex()}>{r.price}</div><div style={flex({ fontSize: 18, color: c.down })}>{r.stop && `손절가 ${r.stop}`}</div></div>
        </div>) : <div style={flex({ height: 92, alignItems: "center", color: c.muted })}>{sheet.empty}</div>}
      </div>
      {sheet.rows.length > 0 && <div style={flex({ marginTop: 16, fontSize: 20 })}>{sheet.total}</div>}
      {sheet.rows.length > 0 && <div style={flex({ marginTop: 6, fontSize: 18, color: c.muted })}>{sheet.exit}</div>}
      {sheet.proof && <div style={flex({ marginTop: 6, fontSize: 18, color: c.muted })}>{sheet.proof}</div>}
      {sheet.waiting && <div style={flex({ marginTop: 8, fontSize: 19, whiteSpace: "nowrap", overflow: "hidden" })}>{sheet.waiting}</div>}
      {sheet.record && <div style={flex({ marginTop: 6, fontSize: 18, color: c.muted })}>{sheet.record}</div>}
    </div>, { width, height, fonts })
    return { png: new Uint8Array(await image.arrayBuffer()), title: sheet.title, page: index + 1, pages: sheets.length }
  }))
}
