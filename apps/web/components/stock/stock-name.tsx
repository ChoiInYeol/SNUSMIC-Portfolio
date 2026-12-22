import Link from "next/link"

/** A share's name and code. The name opens its page when a club has written about it (`linked`). */
export function StockName({ name, ticker, linked }: { name: string; ticker: string; linked: boolean }) {
  return (
    <>
      {linked
        ? <Link href={`/stocks/${ticker}`} prefetch={false} className="tap-area underline-offset-4 hover:underline">{name}</Link>
        : name}
      {ticker !== name && <span className="ms-1 text-[0.7rem] font-normal text-muted-foreground">{ticker}</span>}
    </>
  )
}
