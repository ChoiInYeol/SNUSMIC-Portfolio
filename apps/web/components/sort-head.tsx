import { IconArrowDown, IconArrowsSort, IconArrowUp } from "@tabler/icons-react"
import { TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

/** A table heading that sorts by its column. `sorted` is the direction when the table is sorted by it. */
export function SortHead({ label, sorted, onSort, className }: { label: string; sorted: "descending" | "ascending" | null; onSort: () => void; className?: string }) {
  const Icon = !sorted ? IconArrowsSort : sorted === "descending" ? IconArrowDown : IconArrowUp
  return (
    <TableHead scope="col" aria-sort={sorted ?? "none"} className={cn("text-right", className)}>
      <button type="button" onClick={onSort} className="tap-area inline-flex items-center gap-1 rounded-sm font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        {label}<Icon aria-hidden className={cn("size-3.5", !sorted && "opacity-40")} />
      </button>
    </TableHead>
  )
}
