import assert from "node:assert/strict"
import { test } from "node:test"

import type { Share } from "@/lib/schemas"

import { findPlaces, findShares, indexOf, industriesOf } from "../lib/search.ts"

const share = (ticker: string, name: string, more: Partial<Share> = {}): Share => ({
  ticker, name, market: /^\d/.test(ticker) ? "KR" : "US", industry: null, symbol: ticker, rs: 50, reports: 0, since: null, ...more,
})
const SHARES = [
  share("005930", "삼성전자"), share("005935", "삼성전자우", { rs: 90 }), share("009150", "삼성전기", { reports: 5 }), share("207940", "삼성바이오로직스"),
  share("000660", "SK하이닉스", { reports: 3 }), share("033780", "KT&G"), share("035420", "NAVER", { reports: 9 }), share("010950", "S-Oil"),
  share("035720", "카카오"), share("323410", "카카오뱅크", { reports: 2 }), share("086790", "하나금융지주"), share("000001", "과천상사"), share("000002", "하이스코", { symbol: null, reports: 9 }),
  share("122870", "와이지엔터테인먼트"), share("NVDA", "엔비디아", { rs: 3 }), share("BRK-B", "버크셔 해서웨이 Class B"), share("T", "AT&T"), share("TSLA", "테슬라", { rs: 99 }), share("GOOGL", "알파벳 Class A"),
]
const index = indexOf(SHARES, { model: ["086790"], large: ["005930"] })
const found = (typed: string) => findShares(index, typed).shares.map((s) => s.name)
const first = (typed: string) => found(typed)[0]

test("every stage of typing a name finds it", () => {
  for (const typed of ["ㅅ", "사", "삼", "삼ㅅ", "삼서", "삼성", "삼성ㅈ", "삼성저", "삼성전", "삼성전ㅈ", "삼성전자", " 삼성 전자 "]) assert.equal(first(typed), "삼성전자", typed)
  for (const typed of ["하", "한", "하나"]) assert.ok(found(typed).includes("하나금융지주"), typed) // 한 gives its ㄴ to the next syllable
  for (const typed of ["고", "과", "광"]) assert.equal(found(typed).includes("과천상사"), typed !== "광", typed) // ㅗ on the way to ㅘ
})

test("initials find whole names first, also mixed with letters", () => {
  assert.deepEqual(found("ㅅㅅㅈㅈ"), ["삼성전자", "삼성전자우"])
  assert.deepEqual(found("ㅅㅅㅈㄱ"), ["삼성전기"])
  assert.equal(first("sㅎㅇㄴㅅ"), undefined)
  assert.equal(first("skㅎㅇㄴㅅ"), "SK하이닉스")
  assert.deepEqual(found("ㅋㅋㅇㅂㅋ"), ["카카오뱅크"])
  assert.equal(first("ㄳ"), first("ㄱㅅ")) // two initials in a row are typed as one letter
})

test("short forms, Latin letters read aloud and other names", () => {
  assert.equal(first("하닉"), "SK하이닉스")
  assert.equal(first("카뱅"), "카카오뱅크")
  assert.equal(first("에스케이하이닉스"), "SK하이닉스")
  assert.equal(first("케이티앤지"), "KT&G")
  assert.equal(first("kt&g"), "KT&G")
  assert.equal(first("네이버"), "NAVER")
  assert.equal(first("yg"), "와이지엔터테인먼트")
  assert.equal(first("에쓰오일"), "S-Oil")
  assert.equal(first("구글"), "알파벳 Class A")
})

test("codes match from their start, whatever separates a class of shares", () => {
  assert.equal(first("005930"), "삼성전자")
  assert.equal(first("nvda"), "엔비디아")
  for (const typed of ["brk-b", "BRK.B", "brkb"]) assert.equal(first(typed), "버크셔 해서웨이 Class B", typed)
  assert.deepEqual(found("930"), [])
  assert.equal(first("t"), "AT&T")
})

test("keys pressed in the other layout count when nothing else fits", () => {
  assert.equal(first("tkatjdwjswk"), "삼성전자")
  assert.equal(first("ㅜㅍㅇㅁ"), "엔비디아")
  assert.equal(first("ㅅ니ㅁ"), "테슬라")
})

test("better matches first, then traded, common, the model's, the largest, reports and RS", () => {
  assert.deepEqual(found("삼성"), ["삼성전자", "삼성전기", "삼성바이오로직스", "삼성전자우"])
  assert.deepEqual(found("카카오"), ["카카오", "카카오뱅크"])
  assert.deepEqual(found("하").slice(0, 3), ["하나금융지주", "하이스코", "SK하이닉스"])
})

test("nothing typed, or nothing that fits, gives nothing", () => {
  for (const typed of ["", "  ", "!?", "(", "없는종목", "zzzz"]) assert.deepEqual(findShares(index, typed), { shares: [], fit: Infinity }, typed)
})

test("industries need five ranked shares, and places match by any of their words", () => {
  const many = [...Array.from({ length: 5 }, (_, i) => share(`10000${i}`, `가${i}`, { industry: "반도체" })), ...Array.from({ length: 5 }, (_, i) => share(`20000${i}`, `나${i}`, { industry: "조선", rs: i ? 50 : null }))]
  assert.deepEqual(industriesOf(many), [{ market: "KR", name: "반도체", stocks: 5 }])
  const places = [{ href: "/portfolio", name: "보유", note: "", also: ["포트폴리오"] }, { href: "/market", name: "시장", note: "" }]
  assert.deepEqual(findPlaces(places, "포트").places.map((p) => p.href), ["/portfolio"])
  assert.deepEqual(findPlaces(places, "ㅅㅈ"), { places: [places[1]], fit: 0 })
  assert.equal(findPlaces(places, "").fit, Infinity)
})

test("a keystroke over a full universe takes far less than a frame", () => {
  const full = indexOf(Array.from({ length: 2300 }, (_, i) => ({ ...SHARES[i % SHARES.length]!, ticker: String(i).padStart(6, "0") })), { model: [], large: [] })
  const started = performance.now()
  for (let i = 0; i < 20; i++) for (const typed of ["ㅅ", "삼성", "sk", "tkatjd", "하닉"]) findShares(full, typed)
  const each = (performance.now() - started) / 100
  assert.ok(each < 8, `${each.toFixed(2)} ms`)
})
