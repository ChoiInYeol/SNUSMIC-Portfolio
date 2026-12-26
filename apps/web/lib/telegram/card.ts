import { direction, pct, rounded, type Direction } from "../format.ts"

/**
 * An answer of the bot, described once: image.tsx makes a picture of it, and `wordsOf` says the same in text, for a reader
 * who asks for text and for when no picture can be drawn or sent.
 */
export type Figure = { text: string; /** Red for up, blue for down; plain without it. */ way?: Direction | undefined; /** Small, under it. */ note?: string | undefined }
/** A change in %, in its colour. */
export const change = (value: number | null | undefined, digits = 1): Figure => ({ text: pct(value, digits), way: value == null ? undefined : direction(rounded(value, digits)) })
export type Row = { name: string; note?: string | undefined; figures: Figure[] }
/** More holdings than this make a picture too high to be read on a phone, unless their tables are dense. */
export const LONG = 8
export type Line = { name: string; /** A token of the site's theme. */ color: string; dashed?: boolean; values: (number | null)[]; /** What the legend says of it. */ last: Figure }
export type Chart = {
  title: string
  /** What a reader of the text is told instead. */
  words: string
  /** One a point. */
  dates: string[]
  lines: Line[]
  /** `now`: the last price, as it is set on the axis. */
  candles?: { open: number[]; high: number[]; low: number[]; close: number[]; now: string }
  /** Reports of the clubs, by the index of their day, and the prices they expected. */
  reports?: { at: number; name: string }[]
  targets?: { from: number; to: number; price: number }[]
  /** The day the share came into a strategy's portfolio, in that strategy's colour. */
  entries?: { at: number; name: string; color: string }[]
  /** How the axis writes a value; `digits`: how many decimals its steps need. */
  write: (value: number, digits: number) => string
}
export type Bar = { name: string; color: string; /** From 0 to 100, and how far it may reach. */ at: number; most?: number; value: string; note: string }
export type Block =
  | { kind: "part"; title: string; state?: string; /** There is something to do. */ strong?: boolean }
  /** What to do or to watch out for, set off from the rest. The first line leads. */
  | { kind: "todo"; lines: string[] }
  | { kind: "text"; lines: string[]; tone?: "strong" | "quiet" }
  | { kind: "facts"; facts: (Figure & { label: string })[]; /** Name and value on one line. */ inline?: boolean }
  /** `heads`: over the names, then over each figure. `dense`: drawn in two columns, without the notes. */
  | { kind: "table"; title?: string; heads: string[]; rows: Row[]; dense?: boolean }
  | { kind: "bars"; bars: Bar[] }
  | { kind: "chart"; chart: Chart }
export type Card = {
  title: string; sub: string
  /** At the right of the title: the one number the card is about. */
  aside?: { figure: Figure; lines: Figure[] } | undefined
  blocks: Block[]
  /** Under the picture: what a notification shows, and all that is told of it to a reader who cannot see it. */
  caption: string[]
}

const factText = ({ label, text, note }: Figure & { label: string }) => `${label} ${text}${note ? ` (${note})` : ""}`

function linesOf(block: Block): string[] {
  switch (block.kind) {
    case "part": return ["", `[${block.title}]${block.state ? ` ${block.state}` : ""}`]
    case "todo": case "text": return block.lines
    case "facts": return ["", ...block.facts.map(factText)]
    case "bars": return ["", ...block.bars.flatMap((b) => [`${b.name}: ${b.value}`, `  ${b.note}`])]
    case "chart": return ["", block.chart.words]
    case "table": return ["", ...(block.title ? [block.title] : []), ...block.rows.flatMap(({ name, note, figures }) => {
      const said = figures.flatMap(({ text, note }, i) => (text ? [`${block.heads[i + 1]} ${text}${note ? ` (${note})` : ""}`] : []))
      return [`${name}: ${said.join(", ")}`, ...(note ? [`  ${note}`] : [])]
    })]
  }
}

/** What a card sets off from the rest: to do, or to watch out for. */
export const urgentIn = (blocks: Block[]) => blocks.flatMap((block) => (block.kind === "todo" ? block.lines : []))

/** The same in text. */
export const wordsOf = ({ title, sub, aside, blocks }: Card) =>
  [title, sub, ...(aside ? [aside.figure.text, ...aside.lines.map((line) => line.text)] : []), "", ...blocks.flatMap(linesOf)].filter((line, i, all) => line || all[i - 1]).join("\n").trim()
