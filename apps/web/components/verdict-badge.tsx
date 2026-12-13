import { Badge } from "@workspace/ui/components/badge"
import { cn } from "@workspace/ui/lib/utils"

const TONE: Record<string, string> = {
  SOTA: "bg-highlight text-highlight-foreground",
  채택: "bg-accent text-accent-foreground",
}

export function VerdictBadge({ verdict, title }: { verdict: string; title?: string }) {
  return <Badge variant="secondary" title={title} className={cn("border-transparent", TONE[verdict])}>{verdict}</Badge>
}
