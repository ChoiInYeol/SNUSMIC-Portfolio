import { download } from "@/lib/download"
import { industryPath } from "@/lib/links"
import { indexOf, industriesOf, type Index, type Place } from "@/lib/search"

/** What the server tells the search about this site: what the model does with a share, by ticker; the largest shares; the clubs. */
export type SearchContext = { tags: Record<string, string>; large: string[]; clubs: Place[] }
export type Lists = { index: Index; industries: Place[] }

let ready: Lists | null = null
let loading: Promise<Lists> | null = null

export const listsNow = () => ready

/** Every share of the site, downloaded and prepared once per visit. A failure can be tried again. */
export function prepare({ tags, large }: SearchContext): Promise<Lists> {
  loading ??= download("universe").then(({ shares }) => (ready = {
    index: indexOf(shares, { model: Object.keys(tags), large }),
    industries: industriesOf(shares).map((i) => ({ href: industryPath(i.market, i.name), name: i.name, note: `${i.market === "US" ? "미국" : "국내"} ${i.stocks}종목` })),
  })).catch((error: unknown) => {
    loading = null
    throw error
  })
  return loading
}
