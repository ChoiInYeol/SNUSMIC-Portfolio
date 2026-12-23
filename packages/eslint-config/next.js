import next from "@next/eslint-plugin-next"

import { config as react } from "./react.js"

/** @type {import("eslint").Linter.Config[]} */
export const config = [
  { ignores: [".next/**", "next-env.d.ts"] },
  ...react,
  {
    plugins: { "@next/next": next },
    rules: { ...next.configs.recommended.rules, ...next.configs["core-web-vitals"].rules },
  },
]
