import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  transpilePackages: ["@workspace/ui"],
  redirects: async () => [{ source: "/lab/overfit", destination: "/lab#overfit", permanent: true }],
  // The daily refresh commits data only, on code that tests.yml already type-checked when it was pushed;
  // its build sets SKIP_TYPECHECK=1 and keeps the zod parse of apps/web/data as the gate.
  typescript: { ignoreBuildErrors: process.env.SKIP_TYPECHECK === "1" },
  // The Telegram ledger image reads these fonts from disk at request time.
  outputFileTracingIncludes: {
    "/api/telegram/webhook": [
      "../../node_modules/pretendard/dist/public/static/Pretendard-Regular.otf",
      "../../node_modules/pretendard/dist/public/static/Pretendard-Bold.otf",
    ],
  },
}

export default nextConfig
