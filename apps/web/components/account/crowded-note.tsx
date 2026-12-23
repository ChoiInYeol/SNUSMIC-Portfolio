import { IconAlertTriangle } from "@tabler/icons-react"

import { IndustryLink } from "@/components/market/industry-link"
import { STAGE_TEXT } from "@/components/market/stage"
import { crowded, type Slice } from "@/lib/book"
import { pct } from "@/lib/format"

/** Says so when one industry carries more than a third of the money; otherwise nothing. */
export function CrowdedNote({ slices, of }: { slices: Slice[]; of: string }) {
  const one = crowded(slices)
  if (!one) return null
  return (
    <p className="flex gap-2 text-sm/relaxed break-keep">
      <IconAlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{of}의 {pct(one.weight, 0, false)}가 한 업종입니다. <IndustryLink market={one.market} name={one.industry} className="font-semibold" />{one.stage && ` 업종은 지금 ${one.stage} 국면(${STAGE_TEXT[one.stage]})입니다`}{one.stage && "."}</span>
    </p>
  )
}
