import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { type NavItem, pagesOf, sectionOf } from "@/lib/nav"

type Href = NavItem["pages"][number]["href"]

/** The other pages of a section, above its title. Each page says which one it is, so the tabs need no script. */
export function SectionNav({ current }: { current: Href }) {
  const section = sectionOf(current)!
  return (
    <nav aria-label={`${section.label} 메뉴`} className="mb-5 border-b">
      <ul className="-mb-px flex gap-x-3.5 overflow-x-auto sm:gap-x-6">
        {pagesOf(section).map((page) => (
          <li key={page.href}>
            <Link
              href={page.href} aria-current={page.href === current ? "page" : undefined}
              className={cn("block border-b-2 border-transparent pb-2.5 text-sm whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground", page.href === current && "border-foreground font-semibold text-foreground")}
            >{page.label}</Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
