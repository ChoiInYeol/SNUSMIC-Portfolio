import { IconAlertTriangle } from "@tabler/icons-react"

import { IndustryLink } from "@/components/market/industry-link"
import { STAGE_TEXT } from "@/components/market/stage"
import type { Slice } from "@/lib/book"
import { pct } from "@/lib/format"

/** One industry carries more than a third of the money: its name, its weight and how it stands. */
export function CrowdedNote({ slice: { market, industry, stage, weight }, of }: { slice: Slice; of: string }) {
  return (
    <p className="flex gap-2 text-sm/relaxed">
      <IconAlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{of}의 {pct(weight, 0, false)}가 한 업종입니다. <IndustryLink market={market} name={industry} className="font-semibold" />{stage && ` 업종은 지금 ${stage} 국면(${STAGE_TEXT[stage]})입니다.`}</span>
    </p>
  )
}
