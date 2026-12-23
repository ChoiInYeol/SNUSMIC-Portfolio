import { toRows, type Columns } from "@/lib/columns"
import type { CONTRACT } from "@/lib/contract"
import { DOWNLOADS } from "@/lib/downloads"

type File = keyof typeof DOWNLOADS
type Doc<F extends File> = ReturnType<(typeof CONTRACT)[F]["parse"]>

const loading: Partial<Record<File, Promise<unknown>>> = {}

async function read(file: File) {
  const response = await fetch(`/data/${file}.json`)
  if (!response.ok) throw new Error(`${file}: HTTP ${response.status}`)
  return response.json() as Promise<Record<string, unknown>>
}

/**
 * One of the public lists, downloaded once per visit and checked like the server's copy. A failure can be tried again.
 * The schemas come with the list, not with the page: they weigh as much as a list does.
 */
export function download<F extends File>(file: F): Promise<Doc<F>> {
  loading[file] ??= Promise.all([read(file), import("@/lib/contract")])
    .then(([doc, { CONTRACT }]) => CONTRACT[file].parse({ ...doc, [DOWNLOADS[file]]: toRows(doc[DOWNLOADS[file]] as Columns) }))
    .catch((error: unknown) => {
      delete loading[file]
      throw error
    })
  return loading[file] as Promise<Doc<F>>
}
