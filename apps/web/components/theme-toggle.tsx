"use client"

import { IconMoon, IconSun } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { useTheme } from "next-themes"

// The server cannot know the theme, so nothing rendered here depends on it: the icons switch by CSS and the
// label stays the same, which keeps hydration consistent.
export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme()
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label="밝은 화면과 어두운 화면 전환"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
    >
      <IconMoon className="size-4 dark:hidden" aria-hidden />
      <IconSun className="hidden size-4 dark:block" aria-hidden />
    </Button>
  )
}
