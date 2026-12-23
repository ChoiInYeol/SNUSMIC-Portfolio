import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"

/** Cards have no headings to press, so below md the order is chosen here; the best comes first. */
export function SortPick<K extends string>({ value, items, onSort }: { value: K; items: { value: K; label: string }[]; onSort: (key: K) => void }) {
  return (
    <Select value={value} onValueChange={(v) => v && onSort(v as K)} items={items}>
      <SelectTrigger aria-label="정렬" className="md:hidden"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>{items.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  )
}
