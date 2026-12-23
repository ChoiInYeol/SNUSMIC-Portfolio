import { marketData } from "@/lib/data"

import { WatchedShares } from "./watched-shares"

/** The shares starred on this device, with live prices. Shows nothing until there is one: the list is known only to the browser. */
export function WatchList({ className }: { className?: string }) {
  return <WatchedShares stages={Object.fromEntries(marketData.industries.map((i) => [`${i.market} ${i.name}`, i.stage]))} className={className} />
}
