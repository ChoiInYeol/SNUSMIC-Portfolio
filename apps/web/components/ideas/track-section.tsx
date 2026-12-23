import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { date } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"

const LINES = [
  { key: "rule", name: "이 규칙", color: "--chart-1", width: 3 },
  { key: "basket", name: "조건 통과 종목 동일 비중", color: "--chart-3", width: 2 },
  { key: "switch", name: "종목 대신 코스피", color: "--chart-2", width: 2 },
  { key: "index", name: "코스피 계속 보유", color: "--chart-muted", width: 2 },
] as const
const ENOUGH = 5 // sessions: fewer make a stroke, not a line

/** The rule as published, evening by evening, beside what it has to beat. */
export function TrackSection({ track }: { track: NonNullable<Ideas["track"]> }) {
  return (
    <Section id="track" title="리포트 듀얼 모멘텀 전체 성과" description={`${date(track.since)} 저녁의 판단대로 운용한 모의 성과입니다. 올웨더와 매매 비용을 포함하며, 앞으로의 근거는 이 기록뿐입니다.`}>
      <div className="flex flex-col gap-4">
        <KpiList items={LINES.map((line) => ({ label: line.name, value: <Signed value={track[line.key].at(-1)!} /> }))} />
        {track.dates.length >= ENOUGH && (
          <TimeChart label="공개한 뒤 규칙과 코스피의 누적 수익률" dates={track.dates} format="pct" series={LINES.map((line) => ({ key: line.key, label: line.name, color: line.color, width: line.width, values: track[line.key] }))} />
        )}
      </div>
    </Section>
  )
}
