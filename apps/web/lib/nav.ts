/**
 * Every page with a place in the menu, under the one name it has everywhere: the header, the tabs above a page and the
 * search read them here, and tests/nav.test.ts fails when a page is left out. `also` holds other words people look for.
 */
export const NAV = [
  { href: "/", label: "오늘", note: "두 전략이 오늘 사고파는 종목과 학회 리포트 성적", pages: [] },
  {
    href: "/reports", label: "리포트",
    pages: [
      { href: "/reports", label: "전체 리포트", note: "모든 리포트 목록과 업종별 성적" },
      { href: "/clubs", label: "학회 비교", note: "학회별 목표가 도달률과 수익률" },
      { href: "/stats", label: "2배 상승 종목", note: "2배 넘게 오른 종목의 특징", also: ["두 배", "멀티배거"] },
    ],
  },
  { href: "/market", label: "시장", note: "강한 업종과 업종 ETF, 조건에 맞는 종목 찾기", also: ["업종", "종목 찾기", "ETF", "업종 ETF"], pages: [] },
  {
    href: "/strategy", label: "전략",
    pages: [
      { href: "/strategy", label: "두 전략 비교", note: "두 전략과 지수의 과거 수익률", also: ["전략", "성과", "백테스트", "모의 계좌"] },
      { href: "/strategy/top3", label: "상위 3종목", note: "미국에서 수익률이 가장 높은 세 종목", also: ["미국 상승률 상위 3종목", "순위"] },
      { href: "/strategy/dual", label: "듀얼 모멘텀", note: "지수가 오를 때 강한 20종목", also: ["올웨더", "100일선"] },
      { href: "/strategy/goal", label: "목표 금액", note: "저축하며 투자할 때 목표에 닿을 확률", also: ["확률", "저축", "적립식"] },
    ],
  },
  {
    href: "/lab", label: "연구",
    pages: [
      { href: "/lab", label: "매매법 비교", note: "알려진 매매법이 지수를 이겼는지", also: ["실험", "연구", "과최적화", "눌림목"] },
      { href: "/lab/growth", label: "신호 조합", note: "매수 조건에 따른 해마다의 성적", also: ["가계도"] },
      { href: "/lab/trend", label: "지수 추세", note: "상승장에만 강한 종목을 보유한 결과", also: ["코스피 200", "코스닥 150", "200일선"] },
      { href: "/lab/factory", label: "알파 팩토리", note: "해마다 성적 좋던 전략으로 바꾼 결과" },
    ],
  },
] as const

export type NavItem = (typeof NAV)[number]
export type NavPage = { href: string; label: string; note: string; also?: readonly string[] }

/** The pages of one entry; an entry that is a page itself has none. */
export const pagesOf = (item: NavItem): readonly NavPage[] => item.pages

/** Every page once, for the search. */
export const PAGES = NAV.flatMap((item): readonly NavPage[] => ("note" in item ? [item] : item.pages))

/** The entry a page belongs to. */
export const sectionOf = (href: string) => NAV.find((item) => item.href === href || pagesOf(item).some((page) => page.href === href))
