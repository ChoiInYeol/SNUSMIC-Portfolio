"use client"

import { TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { useQueryState } from "@/lib/query"

import { CallSwatch } from "./call-swatch"

/** The chosen report is kept in the address (?mark=), where the chart and the list below it both read it. */
const useMark = () => useQueryState("mark", "")
const CHOSEN = "bg-highlight/40 hover:bg-highlight/40"

export function ReportRow({ id, children }: { id: string; children: React.ReactNode }) {
  const [mark] = useMark()
  return <TableRow aria-selected={mark === id} className={cn(mark === id && CHOSEN)}>{children}</TableRow>
}

export function ReportCard({ id, children }: { id: string; children: React.ReactNode }) {
  const [mark] = useMark()
  return <li className={cn("flex flex-col gap-2 p-3 text-sm transition-colors", mark === id && CHOSEN)}>{children}</li>
}

/** The date of a report as a button that shows it on the chart. */
export function ShowOnChart({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  const [mark, setMark] = useMark()
  return (
    <button
      type="button" aria-pressed={mark === id} aria-label={`${label}, 차트에서 보기`}
      className="tap-area inline-flex items-center gap-1.5 rounded-sm underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
      onClick={() => {
        setMark(id)
        // The page of the share seen before stays in the document, hidden, with a chart of its own.
        const chart = [...document.querySelectorAll<HTMLElement>("#price-chart")].find((element) => element.checkVisibility())
        chart?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })
        chart?.focus({ preventScroll: true })
      }}
    >
      <CallSwatch strong={mark === id} />{children}
    </button>
  )
}
