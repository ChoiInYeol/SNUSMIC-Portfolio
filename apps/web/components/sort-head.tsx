import { IconArrowDown, IconArrowsSort, IconArrowUp } from "@tabler/icons-react"
import { TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

/** A column heading that sorts its table. `desc` is the order in force, null while another column sorts; `detail` is a second line, `children` stand under the button. */
export function SortHead({ label, detail, desc, onSort, className, children }: {
  label: string; detail?: string; desc: boolean | null; onSort: () => void; className?: string; children?: React.ReactNode
}) {
  const Icon = desc == null ? IconArrowsSort : desc ? IconArrowDown : IconArrowUp
  return (
    <TableHead scope="col" aria-sort={desc == null ? "none" : desc ? "descending" : "ascending"} className={cn("text-right", className)}>
      <button type="button" onClick={onSort} className="tap-area inline-flex items-center gap-1 rounded-sm text-inherit font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        {detail ? <span className="flex flex-col items-end leading-tight">{label}<span className="text-[0.65rem] font-normal text-muted-foreground">{detail}</span></span> : label}
        <Icon aria-hidden className={cn("size-3.5 shrink-0", desc == null && "opacity-40")} />
      </button>
      {children}
    </TableHead>
  )
}
