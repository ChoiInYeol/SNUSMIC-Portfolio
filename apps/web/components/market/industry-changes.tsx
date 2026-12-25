import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useState } from "react"

import { StageDot } from "@/components/market/stage"
import { num } from "@/lib/format"
import { dayText, FEW, type Changes, type Move } from "@/lib/rotation"

/** What a returning reader wants first: which industries became leaders, turned up, or stopped leading. The map draws the same ones as trails. */
export function IndustryChanges({ changes, since, weeks, onWeeks, onSelect }: {
  changes: Changes
  since: string
  weeks: 1 | 4
  onWeeks: (weeks: string) => void
  onSelect: (name: string) => void
}) {
  const [open, setOpen] = useState<string | null>(null) // the group shown whole
  const groups = [{ title: "강해진 업종", moves: changes.entered }, { title: "회복하기 시작한 업종", moves: changes.turning }, { title: "약해진 업종", moves: changes.left }]
  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <h3 className="text-base font-semibold tracking-tight">흐름이 바뀐 업종</h3>
          <p className="text-xs text-muted-foreground tabular-nums">{dayText(since)}과 지금의 RS</p>
        </div>
        <SegmentedControl aria-label="비교할 날" value={String(weeks)} onValueChange={(v) => v && onWeeks(String(v))}>
          <SegmentedControlItem value="1">1주 전</SegmentedControlItem>
          <SegmentedControlItem value="4">4주 전</SegmentedControlItem>
        </SegmentedControl>
      </div>
      <dl className="flex flex-col gap-3.5">
        {groups.map(({ title, moves }) => (
          <div key={title} className="flex flex-col gap-1">
            <dt className="flex items-baseline gap-1.5 text-xs font-medium text-muted-foreground">
              {title}{moves.length > 0 && <span className="tabular-nums">{moves.length}개</span>}
              {moves.length > FEW && <button type="button" aria-expanded={open === title} onClick={() => setOpen(open === title ? null : title)} className="tap-area ms-auto rounded-sm text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{open === title ? "접기" : "모두 보기"}<span className="sr-only"> {title}</span></button>}
            </dt>
            <dd>{moves.length ? <ul className="-mx-2 flex flex-col">{(open === title ? moves : moves.slice(0, FEW)).map((m) => <Row key={m.name} move={m} onSelect={onSelect} />)}</ul> : <span className="text-sm text-muted-foreground">없음</span>}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function Row({ move: m, onSelect }: { move: Move; onSelect: (name: string) => void }) {
  return (
    <li>
      <button type="button" onClick={() => onSelect(m.name)} className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-start text-sm outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring">
        <StageDot stage={m.to} />
        <span className="min-w-0 flex-1 truncate">{m.name}</span>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{num(m.before)} → <span className="font-semibold text-foreground">{num(m.rs)}</span></span>
      </button>
    </li>
  )
}
