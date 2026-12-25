import { IconAlertTriangle } from "@tabler/icons-react"

import { IndustryLink } from "@/components/market/industry-link"
import type { Slice } from "@/lib/book"
import { pct } from "@/lib/format"

/** One industry carries more than a third of the money. */
export function CrowdedNote({ slice: { market, industry, weight } }: { slice: Slice }) {
  return (
    <p className="flex gap-2 text-sm/relaxed">
      <IconAlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>투자금의 {pct(weight, 0, false)}가 한 업종(<IndustryLink market={market} name={industry} className="font-semibold" />)에 몰려 있습니다.</span>
    </p>
  )
}
