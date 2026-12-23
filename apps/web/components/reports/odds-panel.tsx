import type { Group } from "@/lib/factors"
import { num, pct } from "@/lib/format"

/** How often reports doubled in each group of one factor, with the 95% interval, against all of them. */
export function OddsPanel({ title, groups, base, domain: [low, high] }: { title: string; groups: Group[]; base: number; domain: [number, number] }) {
  const y = (value: number) => `${100 - ((value - low) / (high - low)) * 100}%`, columns = { gridTemplateColumns: `repeat(${groups.length}, minmax(0, 1fr))` }
  return (
    <figure className="flex min-w-0 flex-col gap-2 rounded-xl border p-3">
      <figcaption className="text-xs font-semibold">{title}</figcaption>
      <div role="img" aria-label={groups.map((g) => `${g.label} ${pct(g.odds.mid, 0, false)}, ${num(g.n)}건`).join("; ")} className="relative h-32">
        <span className="absolute inset-x-0 border-t border-dashed border-foreground/40" style={{ top: y(base) }} />
        {groups.map((g, i) => (
          <span key={g.label} className="absolute inset-y-0" style={{ left: `${((i + 0.5) / groups.length) * 100}%` }}>
            {g.odds.range && <span className="absolute w-0.5 -translate-x-1/2 rounded-full bg-chart-1/40" style={{ top: y(g.odds.range[1]), bottom: `calc(100% - ${y(g.odds.range[0])})` }} />}
            <span className="absolute size-2.5 -translate-1/2 rounded-full bg-chart-1 ring-2 ring-background" style={{ top: y(g.odds.mid) }} />
            <span className="absolute -translate-x-1/2 -translate-y-full pb-0.5 text-sm font-semibold tabular-nums" style={{ top: y(g.odds.range?.[1] ?? g.odds.mid) }}>{pct(g.odds.mid, 0, false)}</span>
          </span>
        ))}
      </div>
      <div aria-hidden className="grid text-center text-[0.6875rem] text-muted-foreground tabular-nums" style={columns}>{groups.map((g) => <span key={g.label}>{g.label}</span>)}</div>
    </figure>
  )
}
