import { pct } from "@/lib/format"

/** What was tried and taken off the page, so the survivors are not read as the only attempts. */
export function Dropped({ items }: { items: { name: string; cagr_pct: number }[] }) {
  if (!items.length) return null
  return (
    <p className="max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
      지수보다 낮아 뺀 것: {items.map((x) => `${x.name} ${pct(x.cagr_pct)}`).join(" / ")}
    </p>
  )
}
