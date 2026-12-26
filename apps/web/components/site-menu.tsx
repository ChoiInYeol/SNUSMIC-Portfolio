"use client"

import { IconChartLine, IconChartTreemap, IconFileText, IconFlask, IconHome } from "@tabler/icons-react"
import {
  NavigationMenu, NavigationMenuContent, NavigationMenuItem, NavigationMenuLink, NavigationMenuList, NavigationMenuTrigger,
} from "@workspace/ui/components/navigation-menu"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"
import { usePathname } from "next/navigation"

import { NAV, type NavItem, pagesOf } from "@/lib/nav"

const ICONS: Record<NavItem["href"], typeof IconHome> = { "/": IconHome, "/reports": IconFileText, "/market": IconChartTreemap, "/strategy": IconChartLine, "/lab": IconFlask }

export function CurrentMenu() {
  return <Menu pathname={usePathname()} />
}

/**
 * The arrow beside a name opens the list of its pages and knows how long to wait and when to close. A pointer on the name
 * counts as one on the arrow, so the list opens from both while the name stays a link.
 */
function onName({ type, currentTarget, clientX, clientY, pointerType, relatedTarget }: React.PointerEvent) {
  currentTarget.nextElementSibling?.dispatchEvent(new PointerEvent(type, { clientX, clientY, pointerType, relatedTarget }))
}

/** One menu for every width: in the header, or on a phone a bar along the bottom, where the thumb is. */
export function Menu({ pathname }: { pathname: string | null }) {
  const under = (path: string) => pathname === path || (path !== "/" && pathname?.startsWith(`${path}/`))
  return (
    <NavigationMenu
      aria-label="주 메뉴" delay={100} closeDelay={200}
      className="max-w-none max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:border-t max-sm:bg-background max-sm:pb-[env(safe-area-inset-bottom)] sm:justify-start"
    >
      <NavigationMenuList className="sm:justify-start">
        {NAV.map((item) => {
          const Icon = ICONS[item.href], pages = pagesOf(item)
          // A share's page is reached from the market's lists; its address does not say so.
          const active = under(item.href) || pages.some((page) => under(page.href)) || (item.href === "/market" && under("/stocks"))
          return (
            <NavigationMenuItem
              key={item.href} value={item.href}
              className={cn("flex items-center text-muted-foreground transition-colors max-sm:flex-1 sm:rounded-md", active && "font-medium max-sm:text-primary sm:bg-accent sm:text-accent-foreground")}
            >
              <NavigationMenuLink
                render={<Link href={item.href} />} aria-current={pathname === item.href ? "page" : active ? "true" : undefined}
                onPointerEnter={onName} onPointerLeave={onName}
                className={cn(
                  "rounded-md whitespace-nowrap hover:bg-transparent hover:text-foreground focus:bg-transparent",
                  "max-sm:h-13 max-sm:flex-1 max-sm:flex-col max-sm:justify-center max-sm:gap-0.5 max-sm:p-0 max-sm:text-[0.7rem] max-sm:leading-none max-sm:focus-visible:ring-inset",
                  "sm:px-2.5 sm:py-1.5 sm:text-sm", pages.length > 0 && "sm:pe-1"
                )}
              >
                <Icon aria-hidden stroke={active ? 2 : 1.75} className="size-5 sm:hidden" />{item.label}
              </NavigationMenuLink>
              {pages.length > 0 && (
                <>
                  <NavigationMenuTrigger aria-label={`${item.label} 메뉴 펼치기`} className="h-8 rounded-md bg-transparent px-1 hover:bg-transparent hover:text-foreground focus:bg-transparent data-open:bg-transparent data-open:hover:bg-transparent data-open:focus:bg-transparent max-sm:hidden [&>svg]:top-0 [&>svg]:ms-0 [&>svg]:me-0.5 [&>svg]:size-3.5" />
                  {/* Its own height: the kit ties it to the panel, which then keeps the size of the list opened first. */}
                  <NavigationMenuContent className="absolute start-0 top-0 h-auto w-max">
                    <ul className="flex w-64 flex-col gap-0.5">
                      {pages.map((page) => (
                        <li key={page.href}>
                          <NavigationMenuLink render={<Link href={page.href} />} current={pathname === page.href} className="flex-col items-start gap-0 px-2.5 py-2 focus-visible:ring-2! focus-visible:ring-ring/60 focus-visible:ring-inset data-current:bg-accent data-current:text-accent-foreground">
                            <span className="text-sm font-medium">{page.label}</span>
                            <span className="text-muted-foreground">{page.note}</span>
                          </NavigationMenuLink>
                        </li>
                      ))}
                    </ul>
                  </NavigationMenuContent>
                </>
              )}
            </NavigationMenuItem>
          )
        })}
      </NavigationMenuList>
    </NavigationMenu>
  )
}
