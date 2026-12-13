"use client"

import { IconCheck, IconCopy, IconShare } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { useEffect, useRef, useState } from "react"

type State = "idle" | "copied" | "failed"

/**
 * Copy button (ui-pattern-atlas copy-button) with the device share sheet beside it where one exists
 * (share-sheet): the text goes to a messenger either by pasting or by picking the app. A cancelled share
 * opens nothing else. When the clipboard is blocked, the text appears selected so it can be copied by hand.
 */
export function CopyShare({ text, title }: { text: string; title: string }) {
  const [state, setState] = useState<State>("idle")
  const [canShare, setCanShare] = useState(false)
  const fallback = useRef<HTMLTextAreaElement>(null)

  useEffect(() => setCanShare(typeof navigator.share === "function"), [])
  useEffect(() => {
    if (state !== "copied") return
    const t = setTimeout(() => setState("idle"), 2000)
    return () => clearTimeout(t)
  }, [state])
  useEffect(() => {
    if (state === "failed") fallback.current?.select()
  }, [state])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setState("copied")
    } catch {
      setState("failed")
    }
  }
  const share = async () => {
    try {
      await navigator.share({ title, text })
    } catch {
      // Cancelled or refused: the user already sees the share sheet close; nothing to add.
    }
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex gap-2">
        <Button variant="outline" size="sm" onClick={copy}>
          {state === "copied" ? <IconCheck className="size-4" aria-hidden /> : <IconCopy className="size-4" aria-hidden />}
          {state === "copied" ? "복사됨" : "글로 복사"}
        </Button>
        {canShare && (
          <Button variant="outline" size="sm" onClick={share}>
            <IconShare className="size-4" aria-hidden />
            공유
          </Button>
        )}
      </div>
      <p role="status" className="text-xs text-muted-foreground empty:hidden">
        {state === "copied" ? "메신저에 붙여 넣으면 됩니다." : state === "failed" ? "복사하지 못했습니다. 아래 글을 직접 복사하세요." : ""}
      </p>
      {state === "failed" && (
        <textarea
          ref={fallback}
          readOnly
          value={text}
          aria-label="복사할 계좌 요약"
          onFocus={(e) => e.currentTarget.select()}
          className="h-40 w-full max-w-md rounded-md border bg-background p-2 text-xs"
        />
      )}
    </div>
  )
}
