"use client"

import { IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { useEffect, useRef, useState } from "react"

import type { SearchContext } from "./lists"
import { onSearch } from "./open"

const load = () => import("./palette")
type Search = Awaited<ReturnType<typeof load>>

const isTyping = (target: EventTarget | null) => target instanceof Element && target.closest("input:not([type=radio], [type=checkbox]), textarea, select, [contenteditable]") != null

/**
 * Opens the search: this button, Ctrl/⌘ K, or / anywhere outside a text field. Its code and the list of shares are fetched
 * when a reader reaches for it, never with the page.
 */
export function SearchButton(context: SearchContext) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState<Search | null>(null)
  const [failed, setFailed] = useState(false)
  const button = useRef<HTMLButtonElement>(null)

  const reach = () => { load().then(({ prepare }) => prepare(context)).catch(() => {}) } // a failure shows when the search opens

  // Not a lazy component: when its download fails, that would replace the whole page with an error.
  useEffect(() => {
    if (open && !search) load().then((module) => { setSearch(module); setFailed(false) }, () => { setOpen(false); setFailed(true) })
  }, [open, search])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Control" || event.key === "Meta") return void load().catch(() => {})
      // The key's place on the keyboard: with the Korean layout on, K types ㅏ.
      const combined = (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.code === "KeyK"
      const slash = event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey && !isTyping(event.target)
      if (!combined && !slash) return
      event.preventDefault()
      setOpen((on) => slash || !on)
    }
    window.addEventListener("keydown", onKey)
    const forget = onSearch(() => setOpen(true))
    return () => { window.removeEventListener("keydown", onKey); forget() }
  }, [])

  return (
    <>
      <Button
        ref={button} variant="outline" size="lg" aria-label="종목 검색" aria-haspopup="dialog" aria-expanded={open} aria-keyshortcuts="Control+K Meta+K /"
        onClick={() => setOpen(true)} onPointerEnter={reach} onFocus={reach}
        className="justify-start text-muted-foreground max-md:size-8 max-md:justify-center max-md:border-transparent max-md:bg-transparent! max-md:px-0 md:w-44 lg:w-56"
      >
        <IconSearch aria-hidden className="max-md:text-foreground" />
        <span className="hidden md:inline">종목 검색</span>
        <kbd aria-hidden className="ms-auto hidden rounded-sm border px-1.5 font-sans text-[0.65rem] leading-4 md:inline">/</kbd>
      </Button>
      {failed && <p role="alert" className="absolute inset-x-0 top-full border-b bg-background px-4 py-2 text-center text-xs">검색 창을 열지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.</p>}
      {search && <search.Palette {...context} open={open} onOpenChange={setOpen} back={button} />}
    </>
  )
}
