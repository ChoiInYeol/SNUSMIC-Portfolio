"use client";

import { useSyncExternalStore } from "react";
import { AlertTriangle } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

// The site is static, so staleness must be judged in the viewer's browser against the data's
// valuation date, not at build time. Renders nothing on the server and before hydration.
const noopSubscribe = () => () => {};
const todayKst = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });

/** Calendar days after which a valuation counts as stale (covers a long weekend plus a holiday). */
const STALE_DAYS = 5;

/** `site`: the dataset-wide banner rendered by the root layout; otherwise an account valuation notice. */
export function StaleNotice({ asOf, site = false }: { asOf: string; site?: boolean }) {
  const today = useSyncExternalStore(noopSubscribe, todayKst, () => null);
  if (!today) return null;
  const days = Math.round((Date.parse(`${today}T00:00:00Z`) - Date.parse(`${asOf}T00:00:00Z`)) / 86_400_000);
  if (days <= STALE_DAYS) return null;
  const notice = (
    <Alert className={site ? "border-warn/60" : "mb-3 border-warn/60"}>
      <AlertTriangle className="size-4 text-warn" aria-hidden="true" />
      <AlertTitle>{site ? "데이터가 오래되었습니다" : "평가가 오래되었습니다"}</AlertTitle>
      <AlertDescription>
        {site ? "시세·신호 기준일" : "평가 기준일"} <span className="tabular-nums">{asOf}</span>이 오늘(KST{" "}
        <span className="tabular-nums">{today}</span>)보다 <span className="tabular-nums">{days}</span>일 앞섭니다. 시세 수집 또는 갱신 작업이 멈췄을 수 있습니다.
      </AlertDescription>
    </Alert>
  );
  return site ? <div className="mx-auto max-w-[1500px] px-4 pt-4 sm:px-8">{notice}</div> : notice;
}
