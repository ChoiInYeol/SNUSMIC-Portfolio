import hooks from "eslint-plugin-react-hooks"

import { config as base } from "./base.js"

/** @type {import("eslint").Linter.Config[]} */
export const config = [
  ...base,
  hooks.configs.flat.recommended,
  {
    // Only the React Compiler minds these two, and it is not switched on. A chart is changed from inside an effect.
    rules: { "react-hooks/immutability": "off", "react-hooks/preserve-manual-memoization": "off" },
  },
]
