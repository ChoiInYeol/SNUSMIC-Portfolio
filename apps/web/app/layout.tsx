import type { Metadata, Viewport } from "next"
import localFont from "next/font/local"
import { Suspense } from "react"
import "@workspace/ui/globals.css"

import { InlineScript } from "@/components/inline-script"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { ThemeProvider } from "@/components/theme-provider"
import { strategiesData } from "@/lib/data"
import { SITE } from "@/lib/links"
import { endedAt } from "@/lib/moments"
import { QuerySync } from "@/lib/query"

// scripts/font.ts makes the file. Not preloaded: on a slow phone it took the line from the styles and the page came 0.1 s later.
const pretendard = localFont({ src: "../fonts/pretendard.woff2", weight: "400 700", variable: "--font-pretendard", preload: false })

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Verdict Archive", template: "%s · Verdict Archive" },
  description: "두 가지 주식 전략이 지금 사고파는 종목을 매일 저녁 공개하고, 대학 투자학회의 리포트가 실제로 맞았는지 주가로 확인합니다.",
  // Each page's own title and description fill the link preview.
  openGraph: { type: "website", siteName: "Verdict Archive", locale: "ko_KR" },
}

// A phone's menu lies along the bottom edge and has to know where the home bar is. The body keeps clear of the notch at the sides.
export const viewport: Viewport = { viewportFit: "cover" }

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={pretendard.variable} suppressHydrationWarning>
      <body className="flex min-h-svh flex-col ps-[env(safe-area-inset-left)] pe-[env(safe-area-inset-right)] font-sans antialiased">
        {/* For the `ended:` classes: long after the last update, no share is marked as one to hold or to buy. */}
        <InlineScript html={`if(Date.now()>=${Math.min(...strategiesData.map(endedAt))})document.documentElement.dataset.ended=""`} />
        <Suspense><QuerySync /></Suspense>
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
