"use client"

import { IconCheck, IconChevronDown, IconMinus, IconX } from "@tabler/icons-react"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { Fragment, useState } from "react"

import { GapBar } from "@/components/charts/spread"
import { date, direction, num, pct } from "@/lib/format"
import { useQueryState } from "@/lib/query"
import type { Factory } from "@/lib/schemas"

import { SortHead } from "./sort-head"

type Strategy = Factory["strategies"][number]
type GateKey = keyof Strategy["gates"]

const LISTS = [{ key: "all", name: "전체" }, { key: "REPORTS", name: "리포트 종목" }, { key: "KOSPI200", name: "코스피 200" }, { key: "KOSDAQ150", name: "코스닥 150" }] as const
const LIST_NAME = Object.fromEntries(LISTS.map((l) => [l.key, l.name]))
export const GATES: { key: GateKey; name: string; what: string }[] = [
  { key: "signal", name: "신호", what: "점수가 높은 종목이 다음 달 실제로 더 올랐으면 통과" },
  { key: "later", name: "그 뒤 성적", what: "설정을 고른 뒤의 기간에도 지수를 넘으면 통과" },
  { key: "neighbours", name: "비슷한 설정", what: "한 단계 바꾼 설정의 80% 이상이 그 뒤 기간에 지수를 넘으면 통과" },
  { key: "walk", name: "해마다 다시 고르기", what: "해마다 그 전까지 가장 좋았던 설정을 골라도 지수를 넘으면 통과" },
  { key: "sure", name: "우연 배제", what: "초과수익의 t값이 3보다 크면 통과. 시험 횟수가 많아 기준을 2보다 높였습니다" },
]

const passed = (s: Strategy) => GATES.filter((g) => s.gates[g.key]).length
const judgedOn = (s: Strategy) => GATES.filter((g) => s.gates[g.key] != null).length
const SORTS: { key: string; name: string; of: (s: Strategy) => number }[] = [
  { key: "passed", name: "통과", of: (s) => passed(s) + s.later_gap / 1000 },
  { key: "later", name: "그 뒤", of: (s) => s.later_gap },
  { key: "whole", name: "전체 기간", of: (s) => s.all_gap },
  { key: "fall", name: "MDD", of: (s) => s.all_mdd },
]
const REACH = 20 // %p at the end of a bar; the few beyond it are cut

function Gate({ state, name }: { state: boolean | null; name?: string }) {
  const [Icon, text] = state == null ? [IconMinus, "해당 없음"] as const : state ? [IconCheck, "통과"] as const : [IconX, "탈락"] as const
  return <span className={cn("inline-flex items-center gap-1", state ? "font-medium" : "text-muted-foreground")}><Icon aria-hidden className={cn("size-4", !state && "opacity-60")} />{name}<span className="sr-only"> {text}</span></span>
}

const Gap = ({ value, plain }: { value: number; plain?: boolean }) => <span className={plain ? "text-muted-foreground" : direction(value) === "up" ? "font-semibold text-up" : "font-semibold text-down"}>{pct(value)}p</span>

/** What a reader asks next about one file: the idea, where it comes from, and which part of the lead came from picking shares. */
function Story({ s, source }: { s: Strategy; source: string }) {
  const parts = [["시장 조건과 대기 자산", s.later_timing, s.all_timing], ["목록 자체", s.later_list, s.all_list], ["종목 선택", s.later_pick, s.all_pick], ["합계", s.later_gap, s.all_gap]] as const
  return (
    <div className="grid gap-x-10 gap-y-4 py-2 text-xs/relaxed whitespace-normal md:grid-cols-[1fr_1.2fr]">
      <div className="flex flex-col gap-2 break-keep">
        <p className="text-sm/relaxed">{s.idea}.</p>
        <p className="text-muted-foreground">{s.source}</p>
        <p className="text-muted-foreground">시험한 설정 {num(s.tried)}가지. {date(s.start)}부터이고, 그 뒤 기간은 {date(s.cut)}부터입니다.</p>
        <a href={`${source}/${s.key}.toml`} className="tap-area w-fit underline underline-offset-4">전략 파일</a>
      </div>
      <table className="w-full caption-top tabular-nums [&_td]:py-1 [&_th]:py-1 [&_th]:font-normal">
        <caption className="mb-1 text-left font-medium">초과수익의 구성, 연 %p</caption>
        <thead className="text-muted-foreground"><tr className="border-b"><th scope="col" className="text-left">나온 곳</th><td /><th scope="col" className="text-right">그 뒤</th><th scope="col" className="text-right">전체</th></tr></thead>
        <tbody>
          {parts.map(([name, later, all], i) => (
            <tr key={name} className={i === 3 ? "border-t font-semibold" : undefined}>
              <th scope="row" className={cn("pe-3 text-left break-keep", i === 3 && "font-semibold!")}>{name}</th>
              <td className="w-2/5"><GapBar value={later} reach={REACH} hollow={!!s.made} /></td>
              <td className="ps-3 text-right">{pct(later).replace("%", "")}</td>
              <td className="ps-3 text-right text-muted-foreground">{pct(all).replace("%", "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Every strategy file with its verdict. The lead in the years the search never saw comes first; the whole period, which holds the years it was picked on, stays quiet. */
export function StrategyFiles({ strategies, source }: { strategies: Strategy[]; source: string }) {
  const [asked, setList] = useQueryState("list", "all"), list = LISTS.some((l) => l.key === asked) ? asked : "all", [sort, setSort] = useQueryState("sort", "passed")
  const [open, setOpen] = useState<string | null>(null)
  const by = SORTS.find((o) => o.key === sort.replace("-", "")) ?? SORTS[0]!, turn = sort.startsWith("-") ? -1 : 1
  const rows = strategies.filter((s) => list === "all" || s.universe === list).sort((a, b) => (by.of(b) - by.of(a)) * turn)
  const groups = [
    { key: "judged", name: "판정한 전략", note: "", rows: rows.filter((s) => !s.made) },
    { key: "made", name: "기록을 쌓는 전략", note: "위 결과를 본 뒤 만들어, 과거 성적은 인정하지 않고 만든 날 이후로 판정합니다.", rows: rows.filter((s) => s.made) },
  ].filter((g) => g.rows.length > 0)
  const judged = groups.find((g) => g.key === "judged")?.rows ?? []
  const toggle = (s: Strategy) => setOpen(open === s.key ? null : s.key)
  const Name = ({ s }: { s: Strategy }) => (
    <button type="button" aria-expanded={open === s.key} onClick={() => toggle(s)} className="tap-area flex w-full items-start gap-1.5 rounded-sm py-1 text-left font-medium break-keep outline-none focus-visible:ring-2 focus-visible:ring-ring">
      <IconChevronDown aria-hidden className={cn("mt-px size-3.5 shrink-0 text-muted-foreground transition-transform", open !== s.key && "-rotate-90")} />
      <span>{s.name} <span className="text-[0.7rem] font-normal whitespace-nowrap text-muted-foreground">{LIST_NAME[s.universe]}</span></span>
    </button>
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl value={list} onValueChange={(value) => setList(value as string)} aria-label="종목 목록">
          {LISTS.map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.name}</SegmentedControlItem>)}
        </SegmentedControl>
        <div className="flex items-center gap-2 text-xs text-muted-foreground md:hidden">
          정렬
          <SegmentedControl value={by.key} onValueChange={(value) => setSort(value as string)} aria-label="정렬">
            {SORTS.map((o) => <SegmentedControlItem key={o.key} value={o.key}>{o.name}</SegmentedControlItem>)}
          </SegmentedControl>
        </div>
      </div>

      <div className="hidden overflow-hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">전략별 초과수익과 다섯 기준의 통과 여부</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">전략</TableHead>
              <SortHead id="later" sort={sort} onSort={setSort} className="w-52 text-right">그 뒤 초과수익</SortHead>
              <SortHead id="whole" sort={sort} onSort={setSort} className="text-right">전체 초과수익</SortHead>
              <SortHead id="fall" sort={sort} onSort={setSort} className="text-right">MDD</SortHead>
              <SortHead id="passed" sort={sort} onSort={setSort} className="border-l ps-3 text-center">통과</SortHead>
              {GATES.map((g) => <TableHead key={g.key} scope="col" className="w-16 px-1 text-center text-[0.7rem] leading-tight font-normal break-keep whitespace-normal text-muted-foreground" title={g.what}>{g.name}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {groups.map((group) => (
              <Fragment key={group.key}>
                {group.note && <TableRow className="hover:bg-transparent"><th scope="colgroup" colSpan={5 + GATES.length} className="px-2 pt-5 pb-2 text-left font-semibold break-keep">{group.name} <span className="font-normal text-muted-foreground">{group.note}</span></th></TableRow>}
                {group.rows.map((s) => (
                  <Fragment key={s.key}>
                    <TableRow className={cn(open === s.key && "border-b-0")}>
                      <th scope="row" className="p-2 text-left font-normal"><Name s={s} /></th>
                      <TableCell><span className="flex items-center gap-3"><GapBar value={s.later_gap} reach={REACH} hollow={!!s.made} className="flex-1" /><span className="w-14 text-right"><Gap value={s.later_gap} plain={!!s.made} /></span></span></TableCell>
                      <TableCell className="text-right text-muted-foreground">{pct(s.all_gap)}p</TableCell>
                      <TableCell className="text-right">{pct(s.all_mdd)}</TableCell>
                      {s.made ? <TableCell colSpan={1 + GATES.length} className="border-l text-center text-muted-foreground">{date(s.made)} 이후로 판정</TableCell> : (
                        <>
                          <TableCell className="border-l ps-3 text-center"><span className={passed(s) ? "font-semibold" : "text-muted-foreground"}>{passed(s)}</span><span className="text-muted-foreground">/{judgedOn(s)}</span></TableCell>
                          {GATES.map((g) => <TableCell key={g.key} className="px-1 text-center"><Gate state={s.gates[g.key]} /></TableCell>)}
                        </>
                      )}
                    </TableRow>
                    {open === s.key && <TableRow className="bg-muted/50 hover:bg-muted/50"><TableCell colSpan={5 + GATES.length} className="px-7 pt-0 pb-4"><Story s={s} source={source} /></TableCell></TableRow>}
                  </Fragment>
                ))}
                {group.key === "judged" && (
                  <TableRow className="hover:bg-transparent">
                    <th scope="row" colSpan={4} className="p-2 text-left font-normal text-muted-foreground">기준별 통과한 전략</th>
                    <TableCell className="border-l" />
                    {GATES.map((g) => <TableCell key={g.key} className="px-1 text-center text-muted-foreground">{judged.filter((s) => s.gates[g.key]).length}/{judged.filter((s) => s.gates[g.key] != null).length}</TableCell>)}
                  </TableRow>
                )}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      </div>

      {groups.map((group) => (
        <div key={group.key} className="md:hidden">
          {group.note && <h3 className="mt-3 mb-2 text-xs font-semibold break-keep">{group.name} <span className="font-normal text-muted-foreground">{group.note}</span></h3>}
          <ul className="divide-y overflow-hidden rounded-xl border">
            {group.rows.map((s) => (
              <li key={s.key} className="flex flex-col gap-1.5 px-3 py-2.5 text-xs tabular-nums">
                <div className="flex items-baseline justify-between gap-3 text-sm"><Name s={s} /><span className="shrink-0 text-right"><span className="sr-only">그 뒤 초과수익 </span><Gap value={s.later_gap} plain={!!s.made} /></span></div>
                <GapBar value={s.later_gap} reach={REACH} hollow={!!s.made} />
                <p className="flex justify-between gap-3 text-muted-foreground"><span>전체 {pct(s.all_gap)}p, MDD {pct(s.all_mdd)}</span><span>{s.made ? `${date(s.made)} 이후로 판정` : `통과 ${passed(s)}/${judgedOn(s)}`}</span></p>
                {open === s.key && (
                  <div className="border-t pt-2">
                    {!s.made && <p className="mb-1 flex flex-wrap gap-x-4 gap-y-1">{GATES.map((g) => <Gate key={g.key} state={s.gates[g.key]} name={g.name} />)}</p>}
                    <Story s={s} source={source} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}

      <details className="text-xs/relaxed text-muted-foreground">
        <summary className="tap-area w-fit cursor-pointer underline-offset-4 hover:text-foreground hover:underline">판정 기준</summary>
        <dl className="mt-2 grid gap-x-8 gap-y-1.5 break-keep sm:grid-cols-2">
          {GATES.map((g) => <div key={g.key}><dt className="me-1.5 inline font-medium text-foreground">{g.name}</dt><dd className="inline">{g.what}</dd></div>)}
        </dl>
      </details>
    </div>
  )
}
