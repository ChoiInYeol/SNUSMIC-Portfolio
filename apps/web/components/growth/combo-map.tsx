"use client"

import { IconFocusCentered, IconMinus, IconPlus } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useEffectEvent, useRef, useState } from "react"

import { useThemeClass } from "@/components/charts/ink"

import { CLOSEST, createMap, type MapData, type MapLook, type MapWords } from "./map-canvas"

type Props = {
  data: MapData
  look: MapLook
  words: MapWords
  /** What a screen reader hears about the node walked to. */
  said: string
  onOver: (node: number | null) => void
  onPick: (node: number | null) => void
  onSign: (key: string) => void
}
const WAYS: Record<string, [number, number]> = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }

/** The canvas with its buttons and keys. The drawing itself knows nothing of React. */
export default function ComboMap({ data, look, words, said, onOver, onPick, onSign }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null), map = useRef<ReturnType<typeof createMap> | null>(null), hiding = useRef<ReturnType<typeof setTimeout>>(undefined)
  const [view, setView] = useState({ zoom: 1, whole: true }), [hint, setHint] = useState(false)
  const theme = useThemeClass()
  const over = useEffectEvent(onOver), pick = useEffectEvent(onPick), sign = useEffectEvent(onSign), begin = useEffectEvent(() => map.current?.show(look))

  useEffect(() => {
    map.current = createMap(canvas.current!, data, words, {
      over: (node) => over(node), pick: (node) => pick(node), sign: (key) => sign(key),
      view: (zoom, whole) => setView((v) => (v.zoom === zoom && v.whole === whole ? v : { zoom, whole })),
      wheel: () => { setHint(true); clearTimeout(hiding.current); hiding.current = setTimeout(() => setHint(false), 1400) },
    })
    begin()
    return () => { map.current?.destroy(); clearTimeout(hiding.current) }
  }, [data, words])
  useEffect(() => map.current?.show(look), [look])
  useEffect(() => map.current?.repaint(), [theme])

  function onKey(event: React.KeyboardEvent) {
    if (event.ctrlKey || event.metaKey || event.altKey) return
    const way = WAYS[event.key]
    if (way) { const next = map.current!.toward(look.focus ?? look.picked, ...way); if (next !== null) onPick(next) }
    else if (event.key === "+" || event.key === "=") map.current!.zoom(1.5)
    else if (event.key === "-") map.current!.zoom(1 / 1.5)
    else if (event.key === "0") map.current!.whole()
    else if (event.key === "Escape") onPick(null)
    else return
    event.preventDefault()
  }

  return (
    <>
      <canvas
        ref={canvas} tabIndex={0} role="application" aria-label="조합 지도. 화살표 키로 조건이 하나만 다른 조합으로 옮겨 가고, 더하기와 빼기 키로 확대하거나 축소합니다." onKeyDown={onKey}
        className="absolute inset-0 size-full cursor-grab touch-pan-y rounded-[inherit] outline-none select-none [-webkit-touch-callout:none] focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
      />
      <p role="status" className="sr-only">{said}</p>
      <p role="status" className="sr-only">{view.zoom > 1 && `${view.zoom}배로 확대`}</p>
      <div className="absolute right-2 bottom-2 flex gap-0.5 rounded-lg border bg-card/85 p-0.5 text-muted-foreground backdrop-blur-xs">
        <Button size="icon" variant="ghost" onClick={() => map.current!.zoom(1 / 1.5)} disabled={view.zoom === 1} aria-label="축소" title="축소"><IconMinus aria-hidden className="size-4" /></Button>
        <Button size="icon" variant="ghost" onClick={() => map.current!.zoom(1.5)} disabled={view.zoom === CLOSEST} aria-label="확대" title="확대 (Ctrl + 휠)"><IconPlus aria-hidden className="size-4" /></Button>
        <Button size="icon" variant="ghost" onClick={() => map.current!.whole()} disabled={view.whole} aria-label="전체 보기" title="전체 보기"><IconFocusCentered aria-hidden className="size-4" /></Button>
      </div>
      <p aria-hidden className={cn("pointer-events-none absolute inset-x-0 top-3 mx-auto w-fit rounded-md bg-foreground/85 px-2.5 py-1 text-xs text-background transition-opacity duration-300", hint ? "opacity-100" : "opacity-0")}>Ctrl 키를 누르고 휠을 돌리면 확대됩니다</p>
    </>
  )
}
