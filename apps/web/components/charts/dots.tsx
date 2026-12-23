import { cn } from "@workspace/ui/lib/utils"

export type Look = "full" | "hollow" | "tick"
const LOOKS = {
  full: "size-2.5 rounded-full border-2 border-background bg-foreground",
  hollow: "size-2.5 rounded-full border-2 border-foreground/70 bg-background",
  tick: "h-3 w-0.5 bg-foreground/70",
} as const
const TONES = { up: "bg-up/60", down: "bg-down/60", mixed: "bg-muted-foreground/35" } as const

/** The mark alone, for a legend. */
export const DotKey = ({ look, children }: { look: Look; children: React.ReactNode }) => <span className="inline-flex items-center gap-1.5"><span aria-hidden className={cn("shrink-0", LOOKS[look])} />{children}</span>

/** A few values of one thing on the scale all rows share, joined by a bar, with a hairline at zero. The bar is coloured when they agree; `all` widens it to the values that the dots are averages of. */
export function Dots({ dots, ends: [least, most], tone = "mixed", all }: { dots: { value: number; look: Look }[]; ends: [number, number]; tone?: keyof typeof TONES; all?: number[] }) {
  const x = (v: number) => 3 + ((v - least) / (most - least)) * 94, values = all ?? dots.map((d) => d.value)
  return (
    <span aria-hidden className="relative block h-3.5 min-w-24">
      <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
      {least <= 0 && most >= 0 && <span className="absolute inset-y-0 w-px bg-muted-foreground/50" style={{ left: `${x(0)}%` }} />}
      <span className={cn("absolute top-1/2 h-1 -translate-y-1/2 rounded-full", TONES[tone])} style={{ left: `${x(Math.min(...values))}%`, right: `${100 - x(Math.max(...values))}%` }} />
      {dots.map((d) => <span key={d.look} className={cn("absolute top-1/2 -translate-1/2", LOOKS[d.look])} style={{ left: `${x(d.value)}%` }} />)}
    </span>
  )
}

/** The scale for some values, zero included, as round numbers. */
export function endsOf(values: number[], step = 5): [number, number] {
  return [Math.min(0, Math.floor(Math.min(...values) / step) * step), Math.max(0, Math.ceil(Math.max(...values) / step) * step)]
}
/** Whether all values point the same way. */
export const toneOf = (values: number[]) => (values.every((v) => v > 0) ? "up" : values.every((v) => v < 0) ? "down" : "mixed")
