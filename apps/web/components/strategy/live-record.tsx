import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Signed } from "@/components/signed"
import { ideasData, placeOf, type FollowedStrategy } from "@/lib/data"
import { num } from "@/lib/format"
import { INSTRUMENTS, type InstrumentKey } from "@/lib/prices/instruments"

import { lookOf } from "./lines"
import { Purchases } from "./purchases"

const SHOWN = 20
const ENOUGH = 5 // sessions: fewer make a stroke, not a line

/** A strategy as published, evening by evening, beside two indexes, and what each share it chose has made. */
export function LiveRecord({ strategy: { key, short, as_of, track, trades, record: r } }: { strategy: FollowedStrategy }) {
  const lines = track ? [{ key, label: short, ...lookOf({ key }), width: 3 as const, values: track.values }, ...track.indexes.map((i) => ({ key: i.key, label: INSTRUMENTS[i.key as InstrumentKey].name, ...lookOf(i), width: 2 as const, values: i.values }))] : []
  const bought = r.picks.filter((p) => p.entry_date), picks = bought.slice(0, SHOWN).map((p) => ({ ...p, name: placeOf(p.market, p.ticker, p.name).name, leaving: trades.some((t) => t.sell.includes(p.ticker)) }))
  const lists = [{ title: "보유 종목", sold: false }, { title: "편출 종목", sold: true }].map((list) => ({ ...list, rows: picks.filter((p) => (p.status === "sold") === list.sold) }))
  return (
    <div className="flex flex-col gap-8">
      {track ? (
        <div className="flex flex-col gap-4">
          <KpiList className="lg:grid-cols-3" items={lines.map((line) => ({ label: line.label, value: <Signed value={line.values.at(-1)!} digits={2} /> }))} />
          {track.dates.length >= ENOUGH && <TimeChart label="공개 후 전략과 지수의 누적 수익률" dates={track.dates} format="pct" series={lines} />}
        </div>
      ) : <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">공개한 뒤 아직 거래일이 지나지 않았습니다. 다음 거래일부터 매일 쌓입니다.</p>}
      {r.scored > 0 && (
        <p className="text-sm/relaxed text-pretty tabular-nums">
          편입 종목 {num(r.scored)}개의 평균 수익률 <Signed value={r.avg_return_pct} className="font-semibold" />, 벤치마크 <Signed value={r.avg_index_pct} />, 벤치마크보다 높은 종목 {num(r.beat)}개
        </p>
      )}
      {lists.map(({ title, sold, rows }) => rows.length > 0 && (
        <section key={title} aria-label={`공개 후 ${title}`} className="flex min-w-0 flex-col gap-3">
          <h3 className="text-sm font-semibold">{title}</h3>
          <Purchases sold={sold} rows={rows} asOf={as_of} levels={{ indices: ideasData.indices, usdkrw: ideasData.usdkrw }} />
        </section>
      ))}
      {bought.length > SHOWN && <p className="text-xs/relaxed text-muted-foreground">최근에 편입한 {SHOWN}종목만 표시합니다.</p>}
    </div>
  )
}
