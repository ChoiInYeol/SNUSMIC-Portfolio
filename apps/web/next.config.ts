import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  transpilePackages: ["@workspace/ui"],
  // The Telegram ledger image reads these fonts from disk at request time.
  outputFileTracingIncludes: {
    "/api/telegram/webhook": [
      "../../node_modules/pretendard/dist/public/static/Pretendard-Regular.otf",
      "../../node_modules/pretendard/dist/public/static/Pretendard-Bold.otf",
    ],
  },
}

export default nextConfig
