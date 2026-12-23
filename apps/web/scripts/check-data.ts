// Every file in data/ against its schema, in well under a second: run by `va refresh` right after the export, and by hand.
import { readdirSync, readFileSync } from "node:fs"

import { CONTRACT } from "../lib/contract.ts"

const folder = new URL("../data/", import.meta.url)
const problems: string[] = []
const files = readdirSync(folder).filter((name) => name.endsWith(".json")).map((name) => name.slice(0, -5))
for (const name of files) if (!(name in CONTRACT)) problems.push(`${name}.json: no schema in lib/contract.ts`)
for (const [name, schema] of Object.entries(CONTRACT)) {
  if (!files.includes(name)) {
    problems.push(`${name}.json: missing`)
    continue
  }
  const result = schema.safeParse(JSON.parse(readFileSync(new URL(`${name}.json`, folder), "utf8")))
  if (!result.success) problems.push(`${name}.json\n${result.error.issues.slice(0, 10).map((i) => `  ${i.path.join(".")}: ${i.message}`).join("\n")}`)
}
if (problems.length) {
  console.error(problems.join("\n"))
  process.exit(1)
}
console.log(`web data ok: ${files.length} files`)
