import { lookOf } from "../../components/strategy/lines.ts"
import { krw } from "../format.ts"
import { chanceText, LONGEST, oddsOf, USUAL, type MonthLine, type Plan } from "../odds.ts"
import { amountText, parseAmount } from "../sizing.ts"
import { STRATEGIES, type StrategyKey } from "../strategies.ts"
import type { Bar, Card } from "./card.ts"

const ASKED = "예: /odds 3000만 월 200만 10억 10년\n순서대로 지금 가진 돈, 매월 넣을 돈, 목표 금액, 기간입니다."
const UNREAD = `금액이나 기간을 읽지 못했습니다. 금액은 1,000억원까지, 기간은 1년에서 ${LONGEST}년까지 계산합니다.`

type Slot = "start" | "monthly" | "goal"
const NAMED: [Slot, RegExp][] = [["monthly", /^(매월|매달|월)$/], ["goal", /^목표(금액|액)?[은는]?$/], ["start", /^(처음|시작|지금|현재)$/]]
const FILLER = /^(금액[은는]?|안에|이내|동안|뒤|후|저축|적립|투자|확률)$/
const LEAST_GOAL = 100_000, TEN_MILLION = 10_000_000

/**
 * "3000만 월 200만 10억 10년": what one has, puts in each month, wants, and by when. An amount is known by the word beside it, or by
 * its place among the others. What is left out is as usual; null when something cannot be read, for a guess would give a wrong chance.
 */
export function readPlan(text: string): Plan | null {
  const plan = { ...USUAL }, period = /(\d+)\s*년/.exec(text)
  const words = text.replace(/(\d+)\s*년/, " ").replace(/,(?=\s|$)/g, " ").replace(/(매월|매달|월|목표|처음)(?=\d)/g, "$1 ").split(/\s+/).filter((word) => word && !FILLER.test(word))
  const slotOf = (word: string | undefined) => NAMED.find(([, name]) => word !== undefined && name.test(word))?.[0]
  if (period) plan.years = Number(period[1])
  else if (words.length > 1 && /^\d{1,2}$/.test(words.at(-1)!) && !slotOf(words.at(-2))) plan.years = Number(words.pop()) // "10억 10"
  if (plan.years < 1 || plan.years > LONGEST) return null

  const sums: { slot?: Slot; won: number; eok: boolean }[] = []
  for (const [i, word] of words.entries()) {
    const slot = slotOf(word), won = parseAmount(word.replace(/씩$/, ""), 0)
    if (slot) { // it names the amount after it, or else the one before: "월 200만", "10억 목표"
      const next = words[i + 1], last = sums.at(-1)
      if (next === undefined || parseAmount(next.replace(/씩$/, ""), 0) === null) { if (!last || last.slot) return null; last.slot = slot }
    } else if (won === null) return null
    else sums.push({ slot: word.endsWith("씩") ? "monthly" : slotOf(words[i - 1]), won, eok: /억원?$/.test(word) })
  }
  // "1억 5천" is one sum; "1억 100만 10억" are three.
  const join = (from: number) => {
    for (let i = sums.length - 1; i > 0; i--) if (sums[i - 1]!.eok && !sums[i]!.slot && sums[i]!.won < 100_000_000 && sums[i]!.won >= from) sums[i - 1] = { ...sums[i - 1]!, won: sums[i - 1]!.won + sums.splice(i, 1)[0]!.won, eok: false }
  }
  join(TEN_MILLION)
  if (sums.length !== 3) join(1)

  const free = (["start", "monthly", "goal"] as const).filter((slot) => !sums.some((sum) => sum.slot === slot)), bare = sums.filter((sum) => !sum.slot), [first, second] = bare
  if (bare.length > free.length || sums.length - bare.length + free.length > 3) return null
  if (bare.length === 1) {
    const after = sums.findIndex((sum) => sum.slot === "monthly"), wanted = first!.won >= USUAL.goal || (after >= 0 && after < sums.indexOf(first!)) // "월 50만 5억"
    first!.slot = free.includes("goal") && (wanted || !free.includes("start")) ? "goal" : free[0]
  } else if (bare.length === 2) {
    if (!free.includes("goal")) [first!.slot, second!.slot] = ["start", "monthly"]
    else if (free.length === 3 && second!.won <= first!.won) [first!.slot, second!.slot] = ["start", "monthly"] // no goal is below what one has
    else { const small: Slot = free.includes("start") ? "start" : "monthly", [less, more] = [...bare].sort((a, b) => a.won - b.won); less!.slot = small; more!.slot = "goal" }
  } else bare.forEach((sum, i) => { sum.slot = free[i] })
  for (const { slot, won } of sums) plan[slot!] = won
  return plan.goal >= LEAST_GOAL ? plan : null
}

/** The chance to reach a sum with each strategy and each index; words alone when it cannot be counted. */
export function oddsAnswer(query: string, lines: MonthLine[]): { card: Card } | { text: string } {
  const plan = readPlan(query)
  if (!plan) return { text: `${UNREAD}\n\n${ASKED}` }
  const { start, monthly, goal, years } = plan, given = `처음 ${amountText(start)}, 매월 ${amountText(monthly)}`
  if (start >= goal) return { text: `${given}, 목표 ${amountText(goal)}, ${years}년\n처음에 넣는 돈이 이미 목표 금액만큼 됩니다. 목표를 더 크게 적어 주세요.\n\n${ASKED}` }
  const odds = oddsOf(lines, plan), title = `${years}년 안에 ${amountText(goal)}에 닿을 확률`
  const bars = lines.map(({ key, name: short }): Bar => {
    const [same, half, none] = odds[key]!, usual = half ?? same!
    return {
      name: key in STRATEGIES ? STRATEGIES[key as StrategyKey].name : short, color: lookOf({ key }).color, value: chanceText(usual.reached), at: usual.reached, ...(half ? { most: same!.reached } : {}),
      note: `${none ? `지수보다 더 번 폭이 그대로면 ${chanceText(same!.reached)}, 없으면 ${chanceText(none.reached)}. ` : ""}${years}년 뒤 보통 ${krw(usual.mid)}, 운이 나쁘면 ${krw(usual.low)}`,
    }
  })
  return { card: {
    title, sub: `${given}. 넣는 돈은 모두 ${amountText(start + 12 * years * monthly)}`,
    blocks: [{ kind: "bars", bars }, { kind: "text", tone: "quiet", lines: [
      "두 전략의 큰 숫자는 지수보다 더 번 폭이 앞으로 절반으로 줄 때입니다. 2020년부터의 월별 수익률을 무작위로 이어 붙이고 세금을 뺀 계산입니다.",
      ...(query ? [] : ["다른 금액은 /odds 3000만 월 200만 10억 10년처럼 지금 가진 돈, 매월 넣을 돈, 목표 금액, 기간을 적어 주세요."]),
    ] }],
    caption: [title, given, ...bars.map((b) => `${b.name} ${b.value}`)],
  } }
}
