import assert from "node:assert/strict"
import { test } from "node:test"

import { createShelves, parseShelf } from "../lib/shelf.ts"

function tab(disk: Map<string, string>) {
  return createShelves(() => ({ getItem: (key) => disk.get(key) ?? null, setItem: (key, value) => { disk.set(key, value) } }))
}

test("the newest share comes first, once, and is still there after a reload", () => {
  const disk = new Map<string, string>(), a = tab(disk)
  for (const ticker of ["005930", "NVDA", "005930"]) a.add("watch", ticker)
  assert.deepEqual(a.get("watch"), ["005930", "NVDA"])
  a.remove("watch", "NVDA")
  assert.deepEqual(tab(disk).get("watch"), ["005930"])
})

test("another tab's change is shown, and only for its own list", () => {
  const disk = new Map<string, string>(), a = tab(disk), b = tab(disk)
  let told = 0
  b.subscribe(() => told++)
  assert.deepEqual(b.get("watch"), [])
  a.add("watch", "BRK-B")
  b.changed("other")
  assert.deepEqual([told, b.get("watch")], [0, []])
  b.changed("watch")
  assert.deepEqual([told, b.get("watch")], [1, ["BRK-B"]])
  disk.clear()
  b.changed(null) // the reader cleared the site's data
  assert.deepEqual(b.get("watch"), [])
})

test("a list stays the same object until it changes, or React would render for ever", () => {
  const a = tab(new Map([["watch", '["005930"]']]))
  assert.equal(a.get("watch"), a.get("watch"))
})

test("opened shares keep the last eight", () => {
  const a = tab(new Map())
  for (let i = 0; i < 12; i++) a.add("recent", `T${i}`)
  assert.deepEqual(a.get("recent"), ["T11", "T10", "T9", "T8", "T7", "T6", "T5", "T4"])
})

test("damaged storage reads as an empty list, and foreign values are dropped", () => {
  for (const raw of [null, "", "{", "null", '{"a":1}', '"005930"']) assert.deepEqual(parseShelf(raw, 100), [])
  assert.deepEqual(parseShelf('["005930",5,null,"<script>","NVDA","NVDA",""]', 100), ["005930", "NVDA"])
})

test("without storage the list lasts for the visit", () => {
  const a = createShelves(() => { throw new Error("denied") })
  a.add("watch", "NVDA")
  assert.deepEqual(a.get("watch"), ["NVDA"])
})
