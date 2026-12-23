"use client"

import { IconBriefcase, IconChartLine, IconChartTreemap, IconFileText, IconHome, IconListCheck } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"
import { usePathname } from "next/navigation"

import { NAV, type NavItem } from "@/lib/nav"

const ICONS: Record<NavItem["href"], typeof IconHome> = {
  "/": IconHome, "/ideas": IconListCheck, "/portfolio": IconBriefcase, "/strategy": IconChartLine, "/market": IconChartTreemap, "/reports": IconFileText,
}

export function CurrentMenu() {
  return <Menu pathname={usePathname()} />
}

/** One menu for every width: in the header, or on a phone a bar along the bottom, where the thumb is and all six fit. */
export function Menu({ pathname }: { pathname: string | null }) {
  const under = (path: string) => pathname === path || pathname?.startsWith(`${path}/`)
  return (
    <nav aria-label="주 메뉴" className="flex max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:border-t max-sm:bg-background max-sm:pb-[env(safe-area-inset-bottom)] sm:flex-1 sm:items-center">
      {NAV.map((item) => {
        const Icon = ICONS[item.href]
        // A share belongs to the market; everything else lies below its entry.
        const active = item.href === "/" ? pathname === "/" : under(item.href) || item.below.some((page) => under(page.href)) || (item.href === "/market" && under("/stocks"))
        return (
          <Link
            key={item.href} href={item.href} aria-current={pathname === item.href ? "page" : active ? "true" : undefined}
            className={cn(
              "text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
              "max-sm:flex max-sm:h-13 max-sm:flex-1 max-sm:flex-col max-sm:items-center max-sm:justify-center max-sm:gap-0.5 max-sm:text-[0.7rem] max-sm:leading-none max-sm:focus-visible:ring-inset",
              "whitespace-nowrap sm:rounded-md sm:px-2.5 sm:py-1.5 sm:text-sm",
              active && "font-medium max-sm:text-primary sm:bg-accent sm:text-accent-foreground"
            )}
          >
            <Icon aria-hidden stroke={active ? 2 : 1.75} className="size-5 sm:hidden" />{item.label}
          </Link>
        )
      })}
    </nav>
  )
}
