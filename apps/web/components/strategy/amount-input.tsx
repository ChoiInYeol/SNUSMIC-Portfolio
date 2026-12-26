"use client"

import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { useRef, useState } from "react"

import { amountText, LIMITS, parseAmount } from "@/lib/sizing"

/**
 * A field that is read as it is typed. What cannot be read is told once the reader leaves it, and counts for nothing: what was
 * there before the edit goes on, not the first half of the entry (2000 of "2000억").
 */
export function TypedInput({ id, label, value, shown, read, error, onValue, className, after, ...rest }: {
  id: string
  label: string
  value: number
  /** `value` as the field writes it. */
  shown: string
  read: (text: string) => number | null
  error: string
  onValue: (value: number) => void
  className: string
  /** A unit behind the field. */
  after?: string
} & Pick<React.ComponentProps<typeof Input>, "inputMode">) {
  const [typed, setTyped] = useState<string | null>(null), [left, setLeft] = useState(false), before = useRef(value)
  const wrong = typed !== null && read(typed) === null
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">{label}</Label>
      <span className="flex items-center gap-1.5 text-sm">
        <Input
          {...rest} id={id} value={typed ?? shown} autoComplete="off" enterKeyHint="done" aria-invalid={wrong && left} aria-describedby={`${id}-error`} className={`text-right font-medium tabular-nums ${className}`}
          onChange={(event) => { setTyped(event.target.value); onValue(read(event.target.value) ?? before.current) }}
          onFocus={(event) => { before.current = value; setLeft(false); event.target.select() }} onBlur={() => { setLeft(true); if (!wrong) setTyped(null) }} onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
        />{after}
      </span>
      <p id={`${id}-error`} role="status" className="max-w-36 text-xs text-destructive empty:hidden">{wrong && left && `${error} 지금은 ${shown}${after ?? ""}으로 계산합니다.`}</p>
    </div>
  )
}

/** A sum of money, typed the way people write it. `none`: it may be nothing. */
export function AmountInput({ none = false, ...props }: { id: string; label: string; value: number; onValue: (won: number) => void; none?: boolean }) {
  return <TypedInput {...props} shown={amountText(props.value)} read={(text) => parseAmount(text, none ? 0 : undefined)} error={`${none ? "0원에서 1,000억원 사이" : LIMITS}로 적어 주세요.`} className="w-36" inputMode="text" />
}
