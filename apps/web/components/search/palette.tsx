"use client"

import { IconRefresh, IconStar, IconStarFilled } from "@tabler/icons-react"
import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@workspace/ui/components/command"
import { Dialog, DialogClose, DialogContent, DialogTitle } from "@workspace/ui/components/dialog"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { createCommandController } from "@ui-sdk/react/command"
import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"

import { toggleWatch, useShelf, useWatched } from "@/components/watch/use-shelf"
import { stockPath } from "@/lib/links"
import { PAGES as EVERY } from "@/lib/nav"
import type { Share } from "@/lib/schemas"
import { findPlaces, findShares, isFund, type Place } from "@/lib/search"

import { listsNow, prepare, type SearchContext } from "./lists"

export { prepare }

const MOST = { shares: 8, places: 4, recent: 5 } // as many as show without scrolling; drawing them is most of the time a key takes
const PAGES: Place[] = EVERY.map((page) => ({ href: page.href, name: page.label, note: page.note, also: page.also && [...page.also] }))

type Props = SearchContext & { open: boolean; onOpenChange: (open: boolean) => void; back: React.RefObject<HTMLElement | null> }

/** Finds shares, industries, clubs and pages. Over the page on a desk, the whole screen above the keyboard on a phone. */
export function Palette({ open, onOpenChange, back, ...context }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={false} initialFocus="input" finalFocus={() => back.current}
        className="top-(--visual-viewport-top,0px) h-(--visual-viewport-height,100dvh) max-w-none translate-y-0 gap-0 overflow-hidden rounded-none p-0 pb-[env(safe-area-inset-bottom)] sm:pb-0 sm:top-[12vh] sm:h-auto sm:max-w-xl sm:rounded-xl"
      >
        <DialogTitle className="sr-only">종목 검색</DialogTitle>
        <Search {...context} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}

function Search({ onDone, ...context }: SearchContext & { onDone: () => void }) {
  const { tags, clubs } = context
  const [query, setQuery] = useState("")
  const [lists, setLists] = useState(listsNow)
  const [tries, setTries] = useState(1)
  const [failed, setFailed] = useState(0)
  const [said, setSaid] = useState("")
  const [command] = useState(createCommandController)
  const watched = useShelf("watch"), recent = useShelf("recent")

  const latest = useRef(context)
  useEffect(() => {
    let current = true
    prepare(latest.current).then((ready) => { if (current) setLists(ready) }, () => { if (current) setFailed(tries) })
    return () => { current = false }
  }, [tries])

  const typed = query.trim() !== ""
  const groups = useMemo(() => {
    if (!typed) return []
    const shares = lists ? findShares(lists.index, query) : { shares: [], fit: Infinity }
    const [industries, schools, pages] = [lists?.industries ?? [], clubs, PAGES].map((places) => findPlaces(places, query))
    return [
      { key: "종목", fit: shares.fit, shares: shares.shares.slice(0, MOST.shares), places: [], more: Math.max(0, shares.shares.length - MOST.shares) },
      ...([["업종", industries], ["학회", schools], ["메뉴", pages]] as const).map(([key, found]) => ({ key, fit: found!.fit, shares: [], places: found!.places.slice(0, MOST.places), more: 0 })),
    ].filter((group) => group.fit < Infinity).sort((a, b) => a.fit - b.fit) // the best one's kind leads: Enter opens the first row
  }, [typed, query, lists, clubs])

  const known = (tickers: string[]) => tickers.flatMap((ticker) => lists?.index.of.get(ticker) ?? [])
  const loading = !lists && failed !== tries
  const row = (share: Share) => <ShareRow key={share.ticker} share={share} tag={tags[share.ticker]} />
  const shelf = (heading: string, tickers: string[]) => tickers.length > 0 && (loading
    ? <CommandGroup heading={heading}>{tickers.slice(0, 3).map((ticker) => <Skeleton key={ticker} className="mx-2.5 my-2 h-8" />)}</CommandGroup>
    : known(tickers).length > 0 && <CommandGroup heading={heading}>{known(tickers).map(row)}</CommandGroup>)

  // The reader's own shares arrive above the pages: Enter should open the first of them.
  const first = known([...watched, ...recent])[0]?.ticker
  useEffect(() => { if (first && command.getQuery() === "") command.setValue(stockPath(first)) }, [first, command])

  /** Shift+Enter puts the highlighted share on the watchlist, or takes it off, and keeps the search open. */
  function onKey(event: React.KeyboardEvent) {
    if (event.key !== "Enter" || !event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.stopPropagation()
    const share = lists?.index.entries.find((entry) => stockPath(entry.share.ticker) === command.getValue())?.share
    if (!share) return
    setSaid(`${watched.includes(share.ticker) ? "관심 종목에서 뺐습니다" : "관심 종목에 넣었습니다"}: ${share.name}`)
    toggleWatch(share.ticker)
  }

  return (
    <Command
      filter={false} query={query} onQueryChange={(next) => setQuery(next)} controller={command}
      onAction={(_, { event }) => { if (!(event instanceof MouseEvent && (event.ctrlKey || event.metaKey || event.shiftKey))) onDone() }}
      announcement={(change) => (typed && change.type === "results" ? `결과 ${change.count}개` : null)} status={loading ? "loading" : lists ? "idle" : "error"}
      className="min-h-0 rounded-none p-0"
    >
      <div className="flex items-center gap-1 border-b p-2" onKeyDownCapture={onKey}>
        <div className="min-w-0 flex-1 *:p-0"><CommandInput placeholder="종목명, 초성, 코드, 업종" enterKeyHint="go" autoComplete="off" autoCorrect="off" spellCheck={false} className="text-base sm:text-sm" /></div>
        <DialogClose render={<Button variant="ghost" size="lg" className="sm:hidden" />}>닫기</DialogClose>
      </div>
      <CommandList className="max-h-none min-h-0 overscroll-contain px-1 not-empty:flex-1 not-empty:py-1 sm:max-h-[min(31rem,64vh)]">
        {typed ? groups.map((group) => (
          <CommandGroup key={group.key} heading={group.key}>
            {group.shares.map(row)}
            {group.places.map((place) => <PlaceRow key={place.href} place={place} />)}
            {group.more > 0 && <div aria-hidden className="px-2.5 py-1.5 text-xs text-muted-foreground tabular-nums">이 밖에 {group.more}종목이 더 있습니다. 이름을 더 입력해 보세요.</div>}
          </CommandGroup>
        )) : (
          <>
            {shelf("관심 종목", watched.slice(0, MOST.shares))}
            {shelf("최근 본 종목", recent.filter((ticker) => !watched.includes(ticker)).slice(0, MOST.recent))}
            <CommandGroup heading="메뉴">{PAGES.map((place) => <PlaceRow key={place.href} place={place} />)}</CommandGroup>
          </>
        )}
      </CommandList>
      {typed && loading && <div className="flex flex-col gap-3 p-3"><Skeleton className="h-8" /><Skeleton className="h-8" /></div>}
      {!lists && !loading && (
        <div className="flex items-center justify-between gap-3 px-3.5 py-3 text-xs" role="alert">
          종목 목록을 불러오지 못했습니다<Button variant="outline" onClick={() => setTries((n) => n + 1)}><IconRefresh data-icon="inline-start" />다시 시도</Button>
        </div>
      )}
      <CommandEmpty className="px-4 empty:p-0">
        {({ empty }) => (typed && lists && empty ? <><span className="font-medium">찾는 종목이 없습니다</span><br /><span className="text-muted-foreground">미국 종목은 한글 이름이나 티커(예: NVDA)로 찾아보세요.</span></> : null)}
      </CommandEmpty>
      <p aria-hidden className="hidden gap-4 border-t px-3.5 py-2 text-[0.65rem] text-muted-foreground sm:flex">
        <span>↑↓ 이동</span><span>Enter 열기</span><span>Shift+Enter 관심 종목에 넣기</span><span className="ms-auto">Esc 닫기</span>
      </p>
      <p role="status" className="sr-only">{said}</p>
    </Command>
  )
}

function ShareRow({ share, tag }: { share: Share; tag: string | undefined }) {
  const watched = useWatched(share.ticker), href = stockPath(share.ticker)
  return (
    <div className="relative">
      <CommandItem value={href} render={<Link href={href} prefetch={false} />} className="gap-3 pe-11">
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline gap-2">
            <span className="truncate text-sm font-medium">{share.name}</span>
            {share.name !== share.ticker && <span className="shrink-0 text-muted-foreground tabular-nums">{share.ticker}</span>}
            {tag && <Badge variant="outline" className="shrink-0 self-center ended:hidden">{tag}</Badge>}
          </span>
          <span className="block truncate text-muted-foreground">{share.market === "US" ? "미국" : "국내"}{isFund(share) && " ETF"}{share.industry && `, ${share.industry}`}{!share.symbol && ", 거래 종료"}</span>
        </span>
        <span className="shrink-0 text-end tabular-nums">
          <span className="block text-sm">{share.rs != null && <><span className="text-xs text-muted-foreground">RS </span><span className="font-semibold">{share.rs}</span></>}</span>
          <span className="block text-muted-foreground">{share.reports > 0 && `리포트 ${share.reports}건`}</span>
        </span>
      </CommandItem>
      {/* For the pointer only: an option may hold no button. From the keyboard Shift+Enter does the same. */}
      <button
        type="button" aria-hidden tabIndex={-1} title={watched ? "관심 종목에서 빼기" : "관심 종목에 넣기"} onPointerDown={(event) => event.preventDefault()} onClick={() => toggleWatch(share.ticker)}
        className="absolute inset-y-0 end-0 grid w-11 place-items-center rounded-md text-muted-foreground hover:text-foreground"
      >
        {watched ? <IconStarFilled className="size-4 text-chart-4" /> : <IconStar className="size-4" />}
      </button>
    </div>
  )
}

function PlaceRow({ place }: { place: Place }) {
  return (
    <CommandItem value={place.href} render={<Link href={place.href} prefetch={false} />} className="min-h-9 justify-between gap-3 text-sm">
      <span className="truncate">{place.name}</span>{place.note && <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{place.note}</span>}
    </CommandItem>
  )
}
