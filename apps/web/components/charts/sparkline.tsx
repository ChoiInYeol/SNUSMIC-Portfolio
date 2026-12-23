import { cn } from "@workspace/ui/lib/utils"

/** A small line without axes, beside a number that says what it is about: it carries the shape only. Colour comes from the text colour. */
export function Sparkline({ values, base, className }: { values: number[]; /** Drawn as a faint level to compare with. */ base?: number | null; className?: string }) {
  if (values.length < 2) return <svg aria-hidden className={cn("h-6 w-16", className)} />
  const all = base == null ? values : [...values, base]
  const low = Math.min(...all), high = Math.max(...all), span = high - low || 1
  const y = (value: number) => 22 - ((value - low) / span) * 20
  const points = values.map((value, i) => `${((i / (values.length - 1)) * 62 + 1).toFixed(1)},${y(value).toFixed(1)}`)
  return (
    <svg aria-hidden viewBox="0 0 64 24" preserveAspectRatio="none" className={cn("h-6 w-16 overflow-visible", className)}>
      {base != null && <line x1="0" x2="64" y1={y(base)} y2={y(base)} stroke="var(--border)" strokeWidth="1" vectorEffect="non-scaling-stroke" />}
      <polyline points={points.join(" ")} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  )
}
