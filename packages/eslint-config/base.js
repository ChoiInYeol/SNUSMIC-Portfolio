import js from "@eslint/js"
import prettier from "eslint-config-prettier"
import tseslint from "typescript-eslint"

/**
 * What every workspace is checked for.
 *
 * @type {import("eslint").Linter.Config[]}
 */
export const config = [
  { files: ["**/*.{js,mjs,ts,tsx}"] }, // without this ESLint looks at JavaScript alone
  js.configs.recommended,
  ...tseslint.configs.recommended,
  prettier,
  {
    rules: {
      "@typescript-eslint/no-unused-vars": ["error", { ignoreRestSiblings: true }], // { key, ...rest } leaves a key out on purpose
    },
  },
]
