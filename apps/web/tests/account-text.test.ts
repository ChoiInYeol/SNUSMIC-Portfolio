import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { accountText, SITE } from "../lib/account-text.ts"
import { StrategyPageSchema } from "../lib/schemas.ts"

const page = StrategyPageSchema.parse(JSON.parse(readFileSync(new URL("../data/strategy.json", import.meta.url), "utf8")))

test("the messenger summary lists every holding and order and ends with the site", { skip: !page.account }, () => {
  const account = page.account!
  const text = accountText(account, "W")
  const lines = text.split("\n")
  assert.match(lines[0]!, /^\[모의 계좌\] \d{4}\.\d{2}\.\d{2} 종가 기준$/)
  for (const p of account.positions) assert.ok(text.includes(p.name), p.name)
  for (const o of account.orders.flatMap((plan) => plan.items)) assert.ok(text.includes(o.name), o.name)
  assert.equal(lines.at(-1), SITE)
  assert.doesNotMatch(text, /[\t—·]/, "messengers reflow tabs, dashes and middle dots")
})
