import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

const PAGES = [
  { href: "/strategy", name: "성과" },
  { href: "/strategy/trend", name: "지수 추세" },
  { href: "/strategy/growth", name: "신호 조합" },
  { href: "/lab", name: "실험" },
  { href: "/lab/factory", name: "알파 팩토리" },
] as const

/** The five pages about strategies. Each page says which one it is, so the menu needs no script. */
export function StrategyNav({ current }: { current: (typeof PAGES)[number]["href"] }) {
  return (
    <nav aria-label="전략 메뉴" className="mb-5 border-b">
      <ul className="-mb-px flex gap-x-4 sm:gap-x-6">
        {PAGES.map((page) => (
          <li key={page.href}>
            <Link
              href={page.href} aria-current={page.href === current ? "page" : undefined}
              className={cn("block border-b-2 border-transparent pb-2.5 text-sm whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground", page.href === current && "border-foreground font-semibold text-foreground")}
            >{page.name}</Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
