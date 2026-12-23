import { download } from "@/lib/download"
import type { Share } from "@/lib/schemas"
import { findShares, indexOf } from "@/lib/search"

/** The shares an unknown code may have meant: one cut off, or a letter too long, still starts like the right one. */
export async function sharesNear(code: string): Promise<Share[]> {
  const index = indexOf((await download("universe")).shares, { model: [], large: [] })
  return [code, code.slice(0, -1)].map((typed) => findShares(index, typed).shares.slice(0, 5)).find((found) => found.length > 0) ?? []
}
