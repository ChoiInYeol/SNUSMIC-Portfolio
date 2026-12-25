"use client"

import { Button } from "@workspace/ui/components/button"
import { useState } from "react"

import { YearRows, type Calendar, type YearGroup } from "@/components/lab/year-rows"

/** The conditions that are no signals: first those with two choices, then those with more; what moved the results least on asking. */
export function Conditions({ groups, first, calendar, full }: { groups: YearGroup[]; first: number; calendar: Calendar; full: number }) {
  const [all, setAll] = useState(false)
  return (
    <div className="flex flex-col gap-4">
      <YearRows caption="매매 조건별 수익률 변화" calendar={calendar} full={full} withStates heads={{ name: "조건", gap: "수익률 변화(연)", count: "수익률이 높아진 해" }} groups={all ? groups : groups.slice(0, first)} />
      {groups.length > first && <Button variant="outline" aria-expanded={all} onClick={() => setAll(!all)} className="mx-auto">{all ? "접기" : `나머지 조건 ${groups.length - first}가지 보기`}</Button>}
    </div>
  )
}
