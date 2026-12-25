import type { Market, Share } from "@/lib/schemas"

/**
 * Finds shares the way they are typed in Korean: a name half written, its initials (ㅅㅅㅈㅈ), a short form (삼전), a code,
 * Latin letters as they are read out (에스케이), or the right keys in the wrong layout (tkatjd, ㅜㅍㅇㅁ).
 */

const INITIALS = [..."ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"], VOWELS = [..."ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"]
const FINALS = ["", ..."ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]
const PARTS: Record<string, string> = {
  ㄳ: "ㄱㅅ", ㄵ: "ㄴㅈ", ㄶ: "ㄴㅎ", ㄺ: "ㄹㄱ", ㄻ: "ㄹㅁ", ㄼ: "ㄹㅂ", ㄽ: "ㄹㅅ", ㄾ: "ㄹㅌ", ㄿ: "ㄹㅍ", ㅀ: "ㄹㅎ", ㅄ: "ㅂㅅ",
  ㅘ: "ㅗㅏ", ㅙ: "ㅗㅐ", ㅚ: "ㅗㅣ", ㅝ: "ㅜㅓ", ㅞ: "ㅜㅔ", ㅟ: "ㅜㅣ", ㅢ: "ㅡㅣ",
}
const KEYS = Object.fromEntries([..."ㄱrㄲrㄴsㄷeㄸeㄹfㅁaㅂqㅃqㅅtㅆtㅇdㅈwㅉwㅊcㅋzㅌxㅍvㅎgㅏkㅐoㅑiㅒoㅓjㅔpㅕuㅖpㅗhㅛyㅜnㅠbㅡmㅣl".matchAll(/../g)].map(([pair]) => [pair[0]!, pair[1]!]))
const FIRST = 0xac00

const syllable = (initial: number, vowel: number, final: number) => String.fromCharCode(FIRST + (initial * 21 + vowel) * 28 + final)
function jamoOf(char: string): [number, number, number] | null {
  const code = char.charCodeAt(0) - FIRST
  return code < 0 || code >= 11_172 ? null : [Math.floor(code / 588), Math.floor(code / 28) % 21, code % 28]
}
const split = (jamo: string) => PARTS[jamo] ?? jamo

/** Letters and digits only, in words: "KT&G" is "kt g", "LG전자" is "lg 전자". */
const wordsOf = (text: string) => text.normalize("NFC").toLowerCase().match(/[a-z]+|\d+|[가-힣]+|[ㄱ-ㅣ]+/g)?.join(" ") ?? ""
const lettersOf = (text: string) => wordsOf(text).replaceAll(" ", "")

const startingWith = (initial: string) => { const i = INITIALS.indexOf(initial); return `[${syllable(i, 0, 0)}-${syllable(i, 20, 27)}]` }

/** One typed letter as a pattern: a bare consonant is any syllable that starts with it. */
function settled(char: string) { return INITIALS.includes(char) ? startingWith(char) : char }

/** The letter being typed: it may still take a final, turn ㅗ into ㅘ, or give its final to the next syllable (한 on the way to 하나). */
function growing(char: string) {
  const jamo = jamoOf(char)
  if (!jamo) return settled(char)
  const [initial, vowel, final] = jamo
  const grown = (from: string, all: string[]) => all.filter((v) => v === from || PARTS[v]?.[0] === from).map((v) => all.indexOf(v))
  if (!final) return `[${grown(VOWELS[vowel]!, VOWELS).map((v) => `${syllable(initial, v, 0)}-${syllable(initial, v, 27)}`).join("")}]`
  const parts = split(FINALS[final]!), moved = parts.at(-1)!
  const stays = syllable(initial, vowel, parts.length > 1 ? FINALS.indexOf(parts[0]!) : 0)
  return `(?:[${grown(FINALS[final]!, FINALS).map((f) => syllable(initial, vowel, f)).join("")}]|${stays} ?${startingWith(moved)})`
}

type Tests = ((text: string) => number | null)[]

/** Tests that say how well a text fits what was typed: 0 is the whole of it, 1 its start, 2 a word's start, 3 inside, 4 a short form. */
function testsFor(typed: string): Tests {
  const chars = [...lettersOf(typed)].flatMap((c) => (INITIALS.includes(split(c)[0]!) ? [...split(c)] : [c]))
  const pattern = chars.map((c, i) => (i === chars.length - 1 ? growing(c) : settled(c)))
  const [tight, short] = [pattern.join(" ?"), pattern.join(".*")]
  const inside = new RegExp(tight), word = new RegExp(`(?:^| )${tight}`), start = new RegExp(`^${tight}`), whole = new RegExp(`^${tight}$`)
  const tests: Tests = [(text) => (!inside.test(text) ? null : !word.test(text) ? 3 : !start.test(text) ? 2 : whole.test(text) ? 0 : 1)]
  if (chars.length > 1 && chars.length < 5 && chars.every(jamoOf)) {
    const loose = new RegExp(`(?:^| )${short}`)
    tests.push((text) => (loose.test(text) ? 4 : null))
  }
  return tests
}
const best = (tests: Tests, texts: string[]) => {
  for (const test of tests) {
    const fits = texts.map(test).filter((fit) => fit != null)
    if (fits.length) return Math.min(...fits)
  }
  return null
}

const LETTERS = Object.fromEntries("에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split(" ").map((name, i) => [String.fromCharCode(97 + i), name]))
const READ: Record<string, string> = {
  naver: "네이버", posco: "포스코", soop: "숲", nice: "나이스", oil: "오일", plus: "플러스", electric: "일렉트릭", ipark: "아이파크", kisco: "키스코", simpac: "심팩", inveni: "인베니", ent: "엔터",
}
/** Latin letters as Koreans read them out: "SK하이닉스" is also 에스케이하이닉스, "KT&G" 케이티앤지. */
const aloud = (text: string) => wordsOf(text.replaceAll("&", "앤")).replace(/[a-z]+/g, (word) => READ[word] ?? (word.length < 5 ? [...word].map((c) => LETTERS[c]).join("") : word))

/** The keys pressed for a text on a Korean keyboard, whichever layout was on. */
const keysOf = (text: string) => [...lettersOf(text)].flatMap((char) => {
  const jamo = jamoOf(char)
  return jamo ? [INITIALS[jamo[0]]!, VOWELS[jamo[1]]!, FINALS[jamo[2]]!] : [char]
}).flatMap((jamo) => [...split(jamo)]).map((jamo) => KEYS[jamo] ?? jamo).join("")

/** Somewhere else to go: an industry, a club or a page. `also` are other words for it. */
export type Place = { href: string; name: string; note: string; also?: string[] }
type Entry = { share: Share; names: string[]; code: string; keys: string }
export type Index = { entries: Entry[]; of: Map<string, Share> }

const ALSO: Record<string, string> = { "010950": "에쓰오일", GOOGL: "구글", GOOG: "구글", META: "페이스북" } // what a share is called, but not by its name
const isPreferred = (s: Share) => s.market === "KR" && !s.ticker.endsWith("0")

/** What puts a share before others that fit as well: `model` are those the model holds or would buy, `large` the largest, the largest first. */
type Wanted = { model: string[]; large: string[] }

/** Prepared once, in the order a reader is likely to want: traded, common, the model's, the largest, then by reports and RS. */
export function indexOf(shares: Share[], wanted: Wanted): Index {
  const model = new Set(wanted.model), large = new Map(wanted.large.map((ticker, i) => [ticker, wanted.large.length - i]))
  const worth = (s: Share) => (s.symbol ? 8e8 : 0) + (isPreferred(s) ? 0 : 4e8) + (model.has(s.ticker) ? 2e8 : 0) + (large.get(s.ticker) ?? 0) * 1e6 + s.reports * 1e3 + (s.rs ?? 0)
  const entries = shares.map((share) => ({
    share, names: [...new Set([wordsOf(share.name), aloud(share.name), ...(ALSO[share.ticker] ? [ALSO[share.ticker]!] : [])])],
    code: wordsOf(share.ticker), keys: keysOf(share.name),
  }))
  return { entries: entries.sort((a, b) => worth(b.share) - worth(a.share)), of: new Map(shares.map((s) => [s.ticker, s])) }
}

/** The shares that fit, best first, and how well the best one does (0 to 5; Infinity for none). */
export function findShares({ entries }: Index, typed: string): { shares: Share[]; fit: number } {
  const letters = lettersOf(typed)
  if (!letters) return { shares: [], fit: Infinity }
  const tests = testsFor(typed), read = /^[a-z]{1,5}$/.test(letters) ? testsFor(aloud(typed)).slice(0, 1) : []
  const tiers: Share[][] = [[], [], [], [], [], []]
  for (const { share, names, code } of entries) {
    const code_fit = tests[0]!(code), read_fit = best(read, names)
    const fits = [best(tests, names), code_fit != null && code_fit < 2 ? code_fit : null, read_fit != null && read_fit < 3 ? 2 : null].filter((fit) => fit != null)
    if (fits.length) tiers[Math.min(...fits)]!.push(share)
  }
  if (tiers.every((tier) => !tier.length)) {
    const keys = keysOf(typed)
    if (keys.length > 1) tiers[5] = entries.filter((e) => e.keys.startsWith(keys) || e.code.replaceAll(" ", "").startsWith(keys)).map((e) => e.share)
  }
  const fit = tiers.findIndex((tier) => tier.length)
  return { shares: tiers.flat(), fit: fit < 0 ? Infinity : fit }
}

export function findPlaces(places: Place[], typed: string): { places: Place[]; fit: number } {
  const tests = lettersOf(typed) ? testsFor(typed).slice(0, 1) : []
  const fits = places.flatMap((place) => { const fit = best(tests, [place.name, ...(place.also ?? [])].map(wordsOf)); return fit == null ? [] : [{ place, fit }] }).sort((a, b) => a.fit - b.fit)
  return { places: fits.map((f) => f.place), fit: fits[0]?.fit ?? Infinity }
}

/** An ETF: it has no rank among the shares and no industry, and no club writes about it. */
export const isFund = (share: Share) => share.rs == null && !share.industry && share.reports === 0

const RANKED = 5 // an industry has a page when at least this many of its shares are ranked

/** The industries with a page, from the shares themselves: the larger ones first, Korean before American. */
export function industriesOf(shares: Share[]): { market: Market; name: string; stocks: number }[] {
  const count = new Map<string, { market: Market; name: string; stocks: number }>()
  for (const s of shares) {
    if (!s.industry || s.rs == null) continue
    const key = `${s.market} ${s.industry}`, seen = count.get(key)
    if (seen) seen.stocks++
    else count.set(key, { market: s.market, name: s.industry, stocks: 1 })
  }
  return [...count.values()].filter((i) => i.stocks >= RANKED).sort((a, b) => a.market.localeCompare(b.market) || b.stocks - a.stocks)
}
