import assert from "node:assert/strict"
import test from "node:test"

import { apart, besideIndex, changesPerYear, spanText, stretches, swarm, worstYear } from "../lib/factory.ts"

test("a difference to the index is said without a sign, and what rounds to zero is neither above nor below", () => {
  assert.equal(besideIndex(0.42), "연 0.4%p 높음")
  assert.equal(besideIndex(-2.46), "연 2.5%p 낮음")
  assert.equal(besideIndex(-68.5, ""), "68.5%p 낮음")
  assert.equal(besideIndex(-0.04), "차이 없음")
  assert.equal(besideIndex(1.9, "연 ", ["높았습니다", "낮았습니다", "같았습니다"]), "연 1.9%p 높았습니다")
})

test("the worst year is one behind the index, and years without data are no years", () => {
  assert.deepEqual(worstYear([2023, 2024, 2025], [null, 4, -68.5]), { year: 2025, gap: -68.5 })
  assert.equal(worstYear([2023, 2024], [0, 4]), null)
})

test("years with the same choice are one stretch, a gap in the years ends it", () => {
  const found = stretches([2013, 2014, 2015, 2017], ["사용", "사용", "사용 안 함", "사용 안 함"])
  assert.deepEqual(found, [{ from: 2013, to: 2014, value: "사용" }, { from: 2015, to: 2015, value: "사용 안 함" }, { from: 2017, to: 2017, value: "사용 안 함" }])
  assert.deepEqual(found.map(spanText), ["2013~2014년", "2015년", "2017년"])
})

test("changes are counted from one year to the next", () => {
  const year = (...values: string[]) => values.map((value, i) => ({ name: String(i), value }))
  assert.equal(changesPerYear([year("a", "b"), year("a", "c"), year("b", "b")]), 1.5)
  assert.equal(changesPerYear([year("a", "b")]), 0)
})

test("dots too close to each other stand in rows of their own", () => {
  const values = [0, 0.5, 1, 5, 5.2], rows = swarm(values, 2)
  values.forEach((v, i) => values.forEach((w, j) => { if (i < j && Math.abs(v - w) < 2) assert.notEqual(rows[i], rows[j]) }))
  assert.equal(rows[0], 0)
  assert.ok(rows.every((row) => Math.abs(row) <= 1))
})

test("combinations of the same name are told apart by what is unusual among them", () => {
  const axes = [{ name: "종목 수", values: ["10", "20"] }, { name: "주기", values: ["매월", "분기"] }], combo = (name: string, ...at: number[]) => ({ name, at })
  assert.deepEqual(apart([combo("RS", 0, 0), combo("RS", 0, 1), combo("RS", 1, 0), combo("고점", 1, 1)], axes), ["", "주기: 분기", "종목 수: 20", ""])
  assert.deepEqual(apart([combo("RS", 1, 0), combo("RS", 0, 0)], axes), ["종목 수: 20", ""]) // of two equally usual the first value is the plain one
})
