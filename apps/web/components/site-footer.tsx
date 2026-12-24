import Link from "next/link"

import { REPO_URL } from "@/lib/format"

export function SiteFooter() {
  return (
    <footer className="border-t max-sm:pb-[calc(3.25rem+env(safe-area-inset-bottom))]">
      <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:justify-between sm:px-6">
        <p>투자 권유가 아닙니다. 과거 성과와 백테스트는 미래 수익을 보장하지 않습니다.</p>
        <p className="flex shrink-0 gap-4 [&>a]:underline-offset-4 [&>a:hover]:text-foreground [&>a:hover]:underline">
          <Link href="/market" className="tap-area">시장과 업종</Link>
          <a href={REPO_URL} className="tap-area">GitHub</a>
        </p>
      </div>
    </footer>
  )
}
