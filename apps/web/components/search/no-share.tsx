"use client"

import { IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { usePathname } from "next/navigation"
import { useEffect, useState } from "react"

import { StockName } from "@/components/stock/stock-name"
import type { Share } from "@/lib/schemas"

import { openSearch } from "./open"

/** An address with a code the site does not know: the shares it may have meant, and the search. */
export function NoShare() {
  const path = usePathname()
  const [near, setNear] = useState<{ code: string; shares: Share[] } | null>(null)
  useEffect(() => {
    let code = path.split("/")[2] ?? ""
    try { code = decodeURIComponent(code) } catch { /* not an encoded name: shown as it is */ }
    let current = true
    // Fetched here: this part travels with every stock page, and almost none needs it.
    import("./near").then(({ sharesNear }) => sharesNear(code)).catch(() => []).then((shares) => { if (current) setNear({ code, shares }) })
    return () => { current = false }
  }, [path])
  return (
    <Empty className="border py-16">
      <EmptyHeader>
        <EmptyTitle><h1>없는 종목입니다</h1></EmptyTitle>
        <EmptyDescription className="break-keep">{near?.code && <><span className="font-medium text-foreground">{near.code.slice(0, 20)}</span> 코드로 찾은 종목이 없습니다. </>}이름이나 초성으로 찾아보세요.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button size="lg" onClick={() => openSearch()}><IconSearch data-icon="inline-start" />종목 검색</Button>
        {near && near.shares.length > 0 && (
          <div className="mt-4 flex flex-col gap-2 text-sm">
            <h2 className="text-xs text-muted-foreground">비슷한 종목</h2>
            <ul className="flex flex-col gap-1.5">{near.shares.map((s) => <li key={s.ticker}><StockName name={s.name} ticker={s.ticker} /></li>)}</ul>
          </div>
        )}
      </EmptyContent>
    </Empty>
  )
}
