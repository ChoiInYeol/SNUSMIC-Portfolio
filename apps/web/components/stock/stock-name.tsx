import Link from "next/link"

import { stockPath } from "@/lib/links"

/** A share's name and code. The name opens its page; `linked={false}` for what has none, such as a fund. */
export function StockName({ name, ticker, linked = true }: { name: string; ticker: string; linked?: boolean }) {
  return (
    <>
      {linked
        ? <Link href={stockPath(ticker)} prefetch={false} className="tap-area underline-offset-4 hover:underline">{name}</Link>
        : name}
      {ticker !== name && <span className="ms-1 text-[0.7rem] font-normal text-muted-foreground">{ticker}</span>}
    </>
  )
}
