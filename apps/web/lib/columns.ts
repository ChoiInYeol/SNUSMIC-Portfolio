/**
 * Lists the browser downloads are sent as columns ({ ticker: [...], name: [...] }) instead of rows: without the keys
 * repeated on every row they are a fifth smaller after compression. scripts/publish-data.ts writes them, and the
 * reader turns them back into rows before zod checks them, so the schemas and the code know rows only.
 */
export type Columns = Record<string, unknown[]>

export function toColumns(rows: Record<string, unknown>[]): Columns {
  const keys = Object.keys(rows[0] ?? {})
  return Object.fromEntries(keys.map((key) => [key, rows.map((row) => row[key])]))
}

export function toRows(columns: Columns): Record<string, unknown>[] {
  const keys = Object.keys(columns)
  return (columns[keys[0]!] ?? []).map((_, i) => Object.fromEntries(keys.map((key) => [key, columns[key]![i]])))
}
