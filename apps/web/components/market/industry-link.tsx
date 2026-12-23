import Link from "next/link"
import { cn } from "@workspace/ui/lib/utils"

import { STAGE_FILL, STAGE_TEXT } from "@/components/market/stage"
import { industryPath } from "@/lib/links"
import type { Market, Stage } from "@/lib/schemas"

/** An industry's name with a dot for its stage, opening the industry's page. */
export function IndustryLink({ market, name, stage, className }: { market: Market; name: string | null; stage?: Stage | null; className?: string }) {
  if (!name) return <span className={cn("text-muted-foreground", className)}>업종 미분류</span>
  return (
    <Link href={industryPath(market, name)} prefetch={false} title={stage ? `${stage}: ${STAGE_TEXT[stage]}` : undefined} className={cn("tap-area inline-flex items-center gap-1.5 underline-offset-4 hover:underline", className)}>
      {stage && <span aria-hidden className={cn("size-2 shrink-0 rounded-full", STAGE_FILL[stage])} />}
      {name}{stage && <span className="sr-only"> ({stage})</span>}
    </Link>
  )
}
