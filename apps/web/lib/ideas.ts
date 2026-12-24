import "server-only"

import ideasJson from "@/data/ideas.json"
import { CONTRACT } from "@/lib/contract"

// Apart from lib/data.ts, as lib/universe.ts is: /api/quotes reads the closes of the indices in it.
export const ideasData = CONTRACT.ideas.parse(ideasJson)
