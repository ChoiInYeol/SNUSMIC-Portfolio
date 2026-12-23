/** The menu, and the pages that belong under each of its entries. The search lists them all. */
export const NAV = [
  { href: "/", label: "오늘", below: [] },
  { href: "/ideas", label: "매수 후보", below: [] },
  { href: "/portfolio", label: "보유", below: [] },
  {
    href: "/strategy", label: "전략",
    below: [{ href: "/strategy/trend", label: "지수 추세 전략" }, { href: "/strategy/growth", label: "리포트 전략 가계도" }, { href: "/lab", label: "실험" }, { href: "/lab/factory", label: "알파 팩토리" }],
  },
  { href: "/market", label: "시장", below: [] },
  { href: "/reports", label: "리포트", below: [{ href: "/clubs", label: "학회 비교" }, { href: "/stats", label: "2배 상승 종목 분석" }] },
] as const
export type NavItem = (typeof NAV)[number]
