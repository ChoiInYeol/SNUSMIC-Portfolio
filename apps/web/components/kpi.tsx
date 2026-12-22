import { cn } from "@workspace/ui/lib/utils"

export type KpiItem = { label: string; value: React.ReactNode; detail?: React.ReactNode }

export function KpiList({ items, className }: { items: KpiItem[]; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border lg:grid-cols-4", className)}>
      {items.map((item) => (
        <div key={item.label} className="flex flex-col gap-1 bg-card p-4 last:odd:col-span-2 lg:last:odd:col-span-1">
          <dt className="text-xs text-muted-foreground">{item.label}</dt>
          <dd className="text-xl font-semibold tracking-tight tabular-nums sm:text-2xl">{item.value}</dd>
          {item.detail && <dd className="text-xs/relaxed text-muted-foreground">{item.detail}</dd>}
        </div>
      ))}
    </dl>
  )
}
