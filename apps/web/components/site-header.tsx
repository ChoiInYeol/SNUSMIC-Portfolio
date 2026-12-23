import Link from "next/link"
import { Suspense } from "react"

import { SearchButton } from "@/components/search/search-button"
import { CurrentMenu, Menu } from "@/components/site-menu"
import { ThemeToggle } from "@/components/theme-toggle"
import { clubsData, ideasData, stocksData, strategyData } from "@/lib/data"

const LARGEST = 30 // of each market: what most people type first, though no club may have written about it
const SEARCH = {
  tags: Object.fromEntries([ // the last one counts
    ...ideasData.lists.flatMap((list) => list.waiting.map((i) => [i.ticker, "매수 대기"])),
    ...ideasData.lists.flatMap((list) => list.items.map((i) => [i.ticker, "매수 후보"])),
    ...strategyData.portfolio.positions.map((p) => [p.ticker, "보유"]),
  ]) as Record<string, string>,
  large: stocksData.stocks.filter((s) => s.size != null && s.size <= LARGEST).sort((a, b) => a.size! - b.size!).map((s) => s.ticker),
  clubs: clubsData.clubs.map((club) => ({ href: `/clubs/${club.key}`, name: club.label, note: `리포트 ${club.total_reports}건` })),
}

/**
 * What depends on the address arrives after the shell, hidden at the end of the page, and a script moves it into place. Without
 * scripts it is shown there, between the header and the footer. The layer comes before the one of Tailwind's `[hidden]` rule, and
 * so wins against its !important.
 */
const WITHOUT_SCRIPTS = `
  @layer theme { body > [hidden]:has(h1) { display: block !important } }
  body > [hidden]:has(h1) { order: 1; flex: 1; width: 100%; max-width: 72rem; margin-inline: auto; padding: 2rem 1rem }
  body:has(> [hidden] h1) > main, figure:has(> div > [data-slot=skeleton]), header [data-slot=skeleton] { display: none }
  body > footer { order: 2 }`

export function SiteHeader() {
  return (
    // The blur sits on a layer of its own: on the header it would hold the phone's bottom bar inside the header.
    <header className="sticky top-0 z-40 border-b before:absolute before:inset-0 before:-z-10 before:bg-background/90 before:backdrop-blur">
      <noscript><style>{WITHOUT_SCRIPTS}</style></noscript>
      <div className="mx-auto flex h-12 max-w-6xl items-center gap-2 px-4 sm:gap-4 sm:px-6">
        <Link href="/" className="tap-area flex items-center gap-2 rounded-sm text-sm font-semibold tracking-tight outline-none focus-visible:ring-2 focus-visible:ring-ring max-sm:me-auto">
          <span aria-hidden className="grid size-5 place-items-center rounded-sm bg-primary text-[0.6rem] font-bold text-primary-foreground">V</span>
          Verdict Archive
        </Link>
        {/* The shell of a route with an address in it, such as a stock's, is built before the address is known. */}
        <Suspense fallback={<Menu pathname={null} />}><CurrentMenu /></Suspense>
        <SearchButton {...SEARCH} />
        <ThemeToggle />
      </div>
    </header>
  )
}
