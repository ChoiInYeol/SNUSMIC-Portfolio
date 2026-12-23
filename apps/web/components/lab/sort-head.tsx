import { IconArrowDown, IconArrowsSort, IconArrowUp } from "@tabler/icons-react"
import { TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

/** The best first, then the worst first, then the order the page began with. `sort` is a column's key, with a minus in front for the worst first. */
const following = (sort: string, id: string) => (sort === id ? `-${id}` : sort === `-${id}` ? null : id)

/** A column heading that sorts its table; the order is kept in the address by the table. */
export function SortHead({ id, sort, onSort, note, className, children }: {
  id: string; sort: string; onSort: (next: string | null) => void; note?: React.ReactNode; className?: string; children: React.ReactNode
}) {
  const active = sort.replace("-", "") === id, up = sort.startsWith("-"), Icon = !active ? IconArrowsSort : up ? IconArrowUp : IconArrowDown
  return (
    <TableHead scope="col" aria-sort={!active ? "none" : up ? "ascending" : "descending"} className={className}>
      <button type="button" onClick={() => onSort(following(sort, id))} className="tap-area inline-flex items-center gap-1 rounded-sm text-inherit font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        {children}<Icon aria-hidden className={cn("size-3.5 shrink-0", !active && "opacity-40")} />
      </button>
      {note}
    </TableHead>
  )
}
