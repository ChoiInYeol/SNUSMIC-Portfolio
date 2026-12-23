"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Suspense } from "react"
import { cn } from "@workspace/ui/lib/utils"

import { ThemeToggle } from "@/components/theme-toggle"

const NAV = [
  { href: "/", label: "오늘", also: [] },
  { href: "/ideas", label: "매수 후보", also: [] },
  { href: "/portfolio", label: "보유", also: [] },
  { href: "/strategy", label: "전략", also: ["/lab"] },
  { href: "/market", label: "시장", also: [] },
  { href: "/reports", label: "리포트", also: ["/clubs", "/stats", "/stocks"] },
] as const

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/90 backdrop-blur">
      <div className="mx-auto flex h-12 max-w-6xl items-center gap-2 px-4 sm:gap-4 sm:px-6">
        <Link href="/" className="tap-area flex items-center gap-2 text-sm font-semibold tracking-tight">
          <span aria-hidden className="grid size-5 place-items-center rounded-sm bg-primary text-[0.6rem] font-bold text-primary-foreground">V</span>
          <span className="hidden sm:inline">Verdict Archive</span>
        </Link>
        {/* The shell of a route with an address in it, such as a stock's, is built before the address is known. */}
        <Suspense fallback={<Menu pathname={null} />}><CurrentMenu /></Suspense>
        <ThemeToggle />
      </div>
    </header>
  )
}

function CurrentMenu() {
  return <Menu pathname={usePathname()} />
}

function Menu({ pathname }: { pathname: string | null }) {
  return (
    <nav aria-label="주 메뉴" className="flex flex-1 items-center overflow-x-auto">
      {NAV.map((item) => {
        const active = item.href === "/" ? pathname === "/" : [item.href, ...item.also].some((path) => pathname?.startsWith(path))
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "rounded-md px-1.5 py-1.5 sm:px-2.5 text-sm whitespace-nowrap text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
              active && "bg-accent font-medium text-accent-foreground"
            )}
          >
            {item.label}
          </Link>
        )
      })}
    </nav>
  )
}
