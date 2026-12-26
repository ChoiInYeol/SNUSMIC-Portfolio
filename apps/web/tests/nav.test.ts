import assert from "node:assert/strict"
import { globSync } from "node:fs"
import { test } from "node:test"

import { NAV, PAGES, pagesOf, sectionOf } from "../lib/nav.ts"
import { findPlaces } from "../lib/search.ts"

// Pages made for one share, club or industry are reached from a list, so the menu leaves them out.
const routes = globSync("app/**/page.tsx").map((file) => file.replaceAll("\\", "/").slice("app".length, -"/page.tsx".length) || "/").filter((route) => !route.includes("["))

test("every page has a place in the menu, and the menu leads only to pages", () => {
  assert.ok(routes.length > 5)
  assert.deepEqual(PAGES.map((page) => page.href).sort(), routes.sort())
})

test("an entry with pages opens the first of them, and each page knows its entry", () => {
  for (const item of NAV) {
    if (pagesOf(item).length) assert.equal(pagesOf(item)[0]!.href, item.href)
    for (const page of pagesOf(item)) assert.equal(sectionOf(page.href), item, page.href)
  }
})

test("the search finds a page by its name, by the entry it is under and by what it used to be called", () => {
  const places = PAGES.map((page) => ({ href: page.href, name: page.label, note: page.note, also: page.also && [...page.also] }))
  const found = (typed: string) => findPlaces(places, typed).places[0]?.href
  for (const page of PAGES) assert.equal(found(page.label), page.href, page.label)
  for (const [typed, href] of [["전략", "/strategy"], ["리포트", "/reports"], ["업종", "/market"], ["ETF", "/market"], ["가계도", "/lab/growth"], ["과최적화", "/lab"], ["실험", "/lab"], ["코스피 200", "/lab/trend"], ["듀얼 모멘텀", "/strategy/dual"], ["미국 상승률", "/strategy/top3"], ["확률", "/strategy/goal"], ["두 배", "/stats"]]) assert.equal(found(typed!), href, typed)
})
