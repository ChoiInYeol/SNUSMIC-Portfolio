import { IconArrowDown, IconArrowUp, IconArrowsSort } from "@tabler/icons-react"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

/** A column heading that sorts. `desc` is the order in force, null while another column sorts. */
export function SortHead({ label, detail, desc, onSort }: { label: string; detail?: string; desc: boolean | null; onSort: () => void }) {
  const Icon = desc == null ? IconArrowsSort : desc ? IconArrowDown : IconArrowUp
  return (
    <TableHead scope="col" aria-sort={desc == null ? "none" : desc ? "descending" : "ascending"} className="text-end">
      <button type="button" onClick={onSort} className="tap-area inline-flex items-center gap-1 rounded-sm font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        <span className="flex flex-col items-end leading-tight">{label}{detail && <span className="text-[0.65rem] font-normal text-muted-foreground">{detail}</span>}</span>
        <Icon aria-hidden className={cn("size-3.5", desc == null && "opacity-40")} />
      </button>
    </TableHead>
  )
}

/** Cards have no headings to press, so below md the order is chosen here; the best comes first. */
export function SortPick<K extends string>({ value, items, onSort }: { value: K; items: { value: K; label: string }[]; onSort: (key: K) => void }) {
  return (
    <Select value={value} onValueChange={(v) => v && onSort(v as K)} items={items}>
      <SelectTrigger aria-label="정렬" className="md:hidden"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>{items.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  )
}
