import type { Trade } from "@/lib/schemas"
import { todoOf } from "@/lib/todo"

/** What is still to be sold and bought, by market with the time it opens. Nothing where there is nothing. */
export function Trades({ trades, at, now }: { trades: Trade[]; at: Date; now: Date | null }) {
  const todo = todoOf(trades, at, now)
  return todo.length > 0 && (
    <div className="flex flex-col gap-2 rounded-lg bg-highlight px-3.5 py-3 text-sm/relaxed text-pretty text-highlight-foreground">
      {todo.map(({ when, lines }) => (
        <div key={when} className="flex flex-col gap-0.5">
          <p className="font-semibold">{when}</p>
          {lines.map((line) => <p key={line}>{line}</p>)}
        </div>
      ))}
    </div>
  )
}

export const Notice = ({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) => (
  <p className="flex gap-2 text-sm/relaxed [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">{icon}<span>{children}</span></p>
)
