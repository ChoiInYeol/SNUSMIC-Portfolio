// One font file with the characters this site writes, in the weights it uses. Pretendard's own split into pieces made
// every page load about ten files of 35 KB, and each one that arrived laid the page out again. A character outside the
// file (a rare one typed into the search) is drawn in the reader's system font.
import { createHash } from "node:crypto"
import { existsSync, globSync, mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { createRequire } from "node:module"

import subsetFont from "subset-font"

const WRITTEN = ["app/**/*.{ts,tsx}", "components/**/*.{ts,tsx}", "lib/**/*.ts", "data/*.json", "../../packages/ui/src/**/*.{ts,tsx}"]
const WEIGHTS = { wght: { min: 400, max: 700 } } // font-normal to font-bold
const FEATURES = ["kern", "tnum", "calt", "ccmp", "liga", "locl", "mark", "mkmk"] // tnum: numbers in columns

const root = new URL("..", import.meta.url), font = new URL("fonts/pretendard.woff2", root), made = new URL("fonts/made.txt", root)
const characters = new Set(Array.from({ length: 95 }, (_, i) => String.fromCharCode(32 + i)))
for (const file of globSync(WRITTEN, { cwd: root })) for (const character of readFileSync(new URL(file.replaceAll("\\", "/"), root), "utf8")) characters.add(character)

const whole = readFileSync(createRequire(import.meta.url).resolve("pretendard/dist/web/variable/woff2/PretendardVariable.woff2"))
const text = [...characters].sort().join("")
const key = createHash("sha256").update(whole).update(text).update(JSON.stringify([WEIGHTS, FEATURES])).digest("hex")
if (!existsSync(font) || !existsSync(made) || readFileSync(made, "utf8") !== key) {
  const file = await subsetFont(whole, text, { targetFormat: "woff2", variationAxes: WEIGHTS, keepFeatures: FEATURES })
  mkdirSync(new URL("fonts/", root), { recursive: true })
  writeFileSync(font, file)
  writeFileSync(made, key)
  console.log(`font: ${characters.size} characters, ${Math.round(file.length / 1024)} KB`)
}
