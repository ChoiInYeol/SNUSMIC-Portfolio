"use client"

import { useEffect } from "react"

import { remember } from "./use-shelf"

/** Notes that the share's page was opened; the search shows the latest ones before anything is typed. */
export function Remember({ ticker }: { ticker: string }) {
  useEffect(() => remember(ticker), [ticker])
  return null
}
