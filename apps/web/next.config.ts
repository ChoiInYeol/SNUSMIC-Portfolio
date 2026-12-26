import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  transpilePackages: ["@workspace/ui"],
  // Every route is a static shell at the CDN; what depends on the address or the reader streams in after it. A link
  // loads the shell of its route once, so a click answers at once. A stock page costs one function call and is not
  // written to the ISR cache: 2,300 pages after every deployment could use up the plan's monthly writes.
  cacheComponents: true,
  partialPrefetching: true,
  // Every build starts from nothing. The stored results of one build stopped every build after it ("from_graphs_inner
  // was canceled", 2026-12-24): a task that was cancelled is stored as failed. They saved about 8 s.
  experimental: { turbopackFileSystemCacheForBuild: false },
  // Pages of earlier versions that people may have kept.
  redirects: async () => [
    { source: "/lab/overfit", destination: "/lab#overfit", permanent: true },
    { source: "/ideas", destination: "/strategy", permanent: true },
    { source: "/strategy/growth", destination: "/lab/growth", permanent: true },
    { source: "/strategy/trend", destination: "/lab/trend", permanent: true },
    { source: "/portfolio", destination: "/strategy#account", permanent: true },
  ],
  // The daily refresh commits data only, on code that tests.yml already type-checked when it was pushed;
  // its build sets SKIP_TYPECHECK=1 and keeps the zod parse of apps/web/data as the gate.
  typescript: { ignoreBuildErrors: process.env.SKIP_TYPECHECK === "1" },
  // The Telegram bot's picture reads these fonts from disk at request time.
  outputFileTracingIncludes: {
    "/api/telegram/webhook": [
      "../../node_modules/pretendard/dist/public/static/Pretendard-Regular.otf",
      "../../node_modules/pretendard/dist/public/static/Pretendard-Bold.otf",
    ],
  },
}

export default nextConfig
