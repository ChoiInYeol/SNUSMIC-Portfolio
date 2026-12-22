import type { Metadata } from "next"
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css"
import "@workspace/ui/globals.css"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { ThemeProvider } from "@/components/theme-provider"
import { SITE } from "@/lib/account-text"

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Verdict Archive", template: "%s · Verdict Archive" },
  description: "대학 투자학회 리서치 리포트의 목표가 적중률과, 그 리포트로 만든 전략의 백테스트 기록.",
  // Each page's own title and description fill the link preview.
  openGraph: { type: "website", siteName: "Verdict Archive", locale: "ko_KR" },
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <body className="flex min-h-svh flex-col font-sans antialiased">
        <ThemeProvider>
          <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-background focus:px-3 focus:py-2 focus:ring-2 focus:ring-ring">
            본문으로 건너뛰기
          </a>
          <SiteHeader />
          <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
            {children}
          </main>
          <SiteFooter />
        </ThemeProvider>
      </body>
    </html>
  )
}
