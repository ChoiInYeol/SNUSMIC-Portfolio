import { useLayoutEffect, useRef } from "react"

/** Rows that change places glide to the new one instead of jumping. Each child carries a `data-key`. */
export function useGlide<T extends HTMLElement>(order: string) {
  const list = useRef<T>(null), tops = useRef(new Map<string, number>())
  useLayoutEffect(() => {
    const before = tops.current, still = window.matchMedia("(prefers-reduced-motion: reduce)").matches, top = list.current!.getBoundingClientRect().top
    tops.current = new Map()
    for (const row of list.current!.children) {
      if (!(row instanceof HTMLElement) || !row.dataset.key) continue
      const now = row.getBoundingClientRect().top - top, was = before.get(row.dataset.key)
      tops.current.set(row.dataset.key, now)
      if (still || !before.size || was === now) continue
      row.animate(was === undefined ? { opacity: [0, 1] } : { transform: [`translateY(${was - now}px)`, "none"] }, { duration: 380, easing: "cubic-bezier(.2,.7,.2,1)" })
    }
  }, [order])
  return list
}
