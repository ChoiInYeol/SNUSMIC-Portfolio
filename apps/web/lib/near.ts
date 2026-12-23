"use client"

import { useEffect, useState, type RefObject } from "react"

/** True once the element is about to scroll into view, and from then on: for what is loaded only for readers who get that far. */
export function useNear(box: RefObject<HTMLElement | null>): boolean {
  const [near, setNear] = useState(false)
  useEffect(() => {
    if (near || !box.current) return
    const watch = new IntersectionObserver(([entry]) => entry?.isIntersecting && setNear(true), { rootMargin: "400px" })
    watch.observe(box.current)
    return () => watch.disconnect()
  }, [near, box])
  return near
}
