import { Button } from "@workspace/ui/components/button"
import { flushSync } from "react-dom"

/**
 * Opens a list that first shows its `first` rows. Reading goes on at the first row that was not there before, and closing
 * the list does not leave the reader far below it.
 */
export function ShowAll({ list, first, label, all, onAll }: { list: React.RefObject<HTMLElement | null>; first: number; label: string; all: boolean; onAll: (all: boolean) => void }) {
  const toggle = (button: HTMLElement) => {
    flushSync(() => onAll(!all))
    if (all) button.scrollIntoView({ block: "nearest" })
    else [...list.current!.querySelectorAll<HTMLElement>(`:is(tr, li):nth-child(${first + 1}) a`)].find((a) => a.offsetParent)?.focus({ preventScroll: true })
  }
  return <Button variant="outline" aria-expanded={all} onClick={(e) => toggle(e.currentTarget)} className="mx-auto scroll-m-24">{all ? "줄이기" : label}</Button>
}
