import type { Metadata, Viewport } from "next"
import localFont from "next/font/local"
import { Suspense } from "react"
import "@workspace/ui/globals.css"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { ThemeProvider } from "@/components/theme-provider"
import { SITE } from "@/lib/account-text"
import { QuerySync } from "@/lib/query"

// scripts/font.ts makes the file. Not preloaded: on a slow phone it took the line from the styles and the page came 0.1 s later.
const pretendard = localFont({ src: "../fonts/pretendard.woff2", weight: "400 700", variable: "--font-pretendard", preload: false })

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Verdict Archive", template: "%s · Verdict Archive" },
  description: "대학 투자학회 리포트의 목표가 도달률과 전략 백테스트.",
  // Each page's own title and description fill the link preview.
  openGraph: { type: "website", siteName: "Verdict Archive", locale: "ko_KR" },
}

// A phone's menu lies along the bottom edge and has to know where the home bar is. The body keeps clear of the notch at the sides.
export const viewport: Viewport = { viewportFit: "cover" }

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={pretendard.variable} suppressHydrationWarning>
      <body className="flex min-h-svh flex-col ps-[env(safe-area-inset-left)] pe-[env(safe-area-inset-right)] font-sans antialiased">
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
