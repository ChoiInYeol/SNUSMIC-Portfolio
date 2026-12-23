"use client"

import { useSyncExternalStore } from "react"

import { createShelves, type Shelf } from "@/lib/shelf"

const shelves = createShelves(() => window.localStorage)
if (typeof window !== "undefined") window.addEventListener("storage", (event) => shelves.changed(event.key))

const NONE: string[] = [] // what the server knows

export const useShelf = (shelf: Shelf) => useSyncExternalStore(shelves.subscribe, () => shelves.get(shelf), () => NONE)
export const useWatched = (ticker: string) => useSyncExternalStore(shelves.subscribe, () => shelves.get("watch").includes(ticker), () => false)
export const toggleWatch = (ticker: string) => (shelves.get("watch").includes(ticker) ? shelves.remove : shelves.add)("watch", ticker)
export const remember = (ticker: string) => shelves.add("recent", ticker)
