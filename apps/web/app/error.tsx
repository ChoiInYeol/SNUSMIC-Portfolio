"use client"

import { Alert, AlertDescription, AlertTitle } from "@workspace/ui/components/alert"
import { Button } from "@workspace/ui/components/button"

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Alert role="alert">
      <AlertTitle>페이지를 그리지 못했습니다</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-3">
        <span>잠시 뒤 다시 시도해 주세요. 계속되면 GitHub 이슈로 알려 주세요.</span>
        <Button variant="outline" size="sm" onClick={reset}>다시 시도</Button>
      </AlertDescription>
    </Alert>
  )
}
