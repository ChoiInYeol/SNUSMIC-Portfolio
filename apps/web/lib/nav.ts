/** The menu, and the pages that belong under each of its entries. */
export const NAV = [
  { href: "/", label: "오늘", below: [] },
  { href: "/reports", label: "리포트", below: [{ href: "/clubs", label: "학회 비교" }, { href: "/stats", label: "2배 상승 종목 분석" }] },
  {
    href: "/strategy", label: "전략",
    below: [{ href: "/strategy/trend", label: "지수 추세 전략" }, { href: "/strategy/growth", label: "리포트 전략 가계도" }, { href: "/lab", label: "실험" }, { href: "/lab/factory", label: "알파 팩토리" }],
  },
] as const
export type NavItem = (typeof NAV)[number]

/** Every page the search lists: those of the menu, and what is reached by a name rather than from it. */
export const PAGES = [...NAV.flatMap((item) => [item, ...item.below]), { href: "/market", label: "시장과 업종" }].map(({ href, label }) => ({ href, label }))
