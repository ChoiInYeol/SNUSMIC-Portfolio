import Link from "next/link"
import { cn } from "@workspace/ui/lib/utils"

import { StageDot } from "@/components/market/stage"
import { industryPath } from "@/lib/links"
import { STAGE_NAME, STAGE_TEXT } from "@/lib/rotation"
import type { Market, Stage } from "@/lib/schemas"

/** An industry's name with a dot for its stage, opening the industry's page. */
export function IndustryLink({ market, name, stage, className }: { market: Market; name: string | null; stage?: Stage | null; className?: string }) {
  if (!name) return <span className={cn("text-muted-foreground", className)}>업종 미분류</span>
  return (
    <Link href={industryPath(market, name)} prefetch={false} title={stage ? `${STAGE_NAME[stage]}: ${STAGE_TEXT[stage]}` : undefined} className={cn("tap-area inline-flex items-center gap-1.5 underline-offset-4 hover:underline", className)}>
      {stage && <StageDot stage={stage} />}
      {name}{stage && <span className="sr-only"> ({STAGE_NAME[stage]})</span>}
    </Link>
  )
}
