"use client"

import { useRemembered } from "@/lib/remember"
import { DEFAULT_CAPITAL, parseAmount } from "@/lib/sizing"
import type { StrategyKey } from "@/lib/strategies"

/** The money a reader puts into a strategy, kept on the device. The amount given for one strategy is the first offered for the other. */
export function useCapital(key: StrategyKey): [number, (won: number) => void] {
  const [any, keepAny] = useRemembered("va:capital", String(DEFAULT_CAPITAL)), [kept, keep] = useRemembered(`va:capital:${key}`, any)
  return [parseAmount(`${kept}원`) ?? DEFAULT_CAPITAL, (won) => { keep(String(won)); keepAny(String(won)) }]
}
