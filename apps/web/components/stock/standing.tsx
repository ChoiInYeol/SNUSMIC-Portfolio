import { RsTrack } from "@/components/market/rs-track"
import type { Place } from "@/lib/standing"

/** Where the share stands in its market, from the lowest to the highest. */
export function Standing({ places }: { places: Place[] }) {
  return (
    <div className="grid grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-3 text-sm">
      <p aria-hidden className="col-start-2 -mb-2 flex justify-between text-[0.65rem] text-muted-foreground"><span>낮음</span><span>높음</span></p>
      <dl className="col-span-3 grid grid-cols-subgrid gap-y-3">
        {places.map(({ key, label, at, text: [side, value] }) => (
          <div key={key} className="col-span-3 grid grid-cols-subgrid items-center">
            <dt className="text-muted-foreground">{label}</dt>
            <dd aria-hidden><RsTrack now={at} before={null} className="w-full" /></dd>
            <dd className="text-right tabular-nums">{side}<span className="font-semibold">{value}</span></dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
