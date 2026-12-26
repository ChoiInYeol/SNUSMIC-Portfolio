# AGENTS.md: Verdict Archive

Rules for AI coding agents (Codex, Claude Code, Cursor) working in this repo. `CLAUDE.md` imports this file; edit rules here only.
Where to change what, how a day runs, recurring problems and known limits: `docs/ARCHITECTURE.md`. Read that page first; open the
other docs only for the area you touch.

## Shape

- **Pipeline (Python 3.12, `uv`)**: the package `verdict/`, one folder per domain, one command `uv run va`. It collects reports,
  transcribes, scores, runs the two followed strategies and writes files. There is no database server.
- **Data lake (`data/`)**: `bronze/` raw and append-only, `silver/` validated, `gold/` aggregates. Every path comes from
  `verdict/lake.py`; never spell `data/...` literals in code.
- **Serving**: `verdict/site/` is the only writer of `apps/web/data/*.json`, one page-shaped model per file, built from gold.
  Display names (clubs, strategies, families, industries) live in `verdict/site/catalog.py`.
- **Web (npm workspaces + turbo)**: `apps/web` is Next.js 16 App Router with React 19; `packages/ui` holds shadcn components (style
  `ui-sdk-mira`, built on `@ui-sdk/react`) and the theme tokens in `src/styles/globals.css`.
  Next 16 differs from older versions: read `node_modules/next/dist/docs/` before using an API you are unsure of.
- **Private data**: ranks, industries and index members come from the private `naver-stock` release through `verdict/market/`. Without
  `NAVER_STOCK_TOKEN` those pages keep their last published values.

## Data contract

1. Python writers are the source of truth. Changing a field means updating the writer, `apps/web/lib/schemas.ts` and the pages that
   read it in the same change. A new file is also listed in `apps/web/lib/contract.ts`.
2. The web reads data only through `apps/web/lib/data.ts` (server-only), which zod-parses every file. Invalid data must fail the
   build; never `as`-cast JSON. One exception: the browser's clock (`lib/prices/session.ts`) imports `calendar.json` itself.
3. Never hand-edit generated files (`data/gold/**`, `apps/web/data/**`). Rerun the writer.
4. `data/gold/signals/{date}.json`, `data/gold/portfolio/ideas/{date}.json`, `data/gold/portfolio/ideas/top3/{date}.json`,
   `data/gold/market/report_trials.jsonl` and `data/bronze/**` are append-only records; never rewrite or delete them.
5. No look-ahead: a signal or score uses only data available at its `as_of` date.
6. **What may be public**: values computed from Naver's data (ranks, percentiles, medians, means of five or more shares). Its prices,
   volumes and accounts, and anything a reader could rebuild them from, stay out of `data/` and `apps/web/data`. No per-share price
   files in git. KRX is never queried: its terms forbid automated collection.
7. Add a page or a field only for something a reader uses. Delete what nothing reads.
8. A new trading idea is a file in `strategies/`, not a new engine (`docs/ALPHA-FACTORY.md`). Every setting tried is recorded; a rule
   thought of after seeing the results carries `made` and is judged only on later days. Rules are chosen on the years before each year
   and looked at year by year and in each state of the market, never by one fixed cut, and no number is taken because it was the best
   in a table of results.
9. Two strategies are followed side by side (`verdict/factory/followed.py`, `docs/STRATEGY.md`): the three strongest American shares
   (`us-top3`) and dual momentum (`dual-momentum`). Pages, evening message and bot show both, and what one of them has to trade is
   never left out: the owner chooses, and would rather know and not buy than miss it. A bold rule that made much in 2020–2023 and
   again since 2024 is offered with its odds and the number of settings tried, not held back for a deep fall. Dual momentum may always
   buy any member of the S&P 500, Nasdaq 100, KOSPI 200 and KOSDAQ 150, as the lists stood that day; shares with a club report come on
   top of them. Never narrow that list.
10. Large tables are column stores (parquet) read lazily with polars, only the columns and rows needed; day-by-day simulations run
   compiled (numba). Load once, then try many settings. A faster path must reproduce the old numbers.

## Judgement

- Existing code records a decision, not a proof. For a slow, repeated or structural problem ask first: can the work be left out, done
  less often, reused, or represented better? Then ask which algorithm or engine fits.
- Say what was measured and what is only expected. When a minute of measuring settles it, measure.
- Fail loudly at the source, keep the last good result, and say how old it is. The site once showed four-week-old prices without a word.
- Delete before adding. Keep routine changes small and plain.

## Frontend rules

- **Rendering** (`cacheComponents`, `partialPrefetching`): every route is a static shell. What depends on the address (params, search
  params, `usePathname`) sits inside `<Suspense>`, or the build fails; `new Date()` and `Math.random()` belong to client code. The
  segment options `dynamic`, `revalidate`, `runtime` and `dynamicParams` are errors.
- **Filters, tabs and sorts** worth sharing live in the address through `useQueryState` (`lib/query.ts`), which keeps the page static.
- **What there is to trade, and how old it is**: pages and bot say it with the same code, `lib/todo.ts`. Text that changes with the
  clock sits in `components/live/stages.tsx`. An evening whose decision did not come is never shown as "nothing to trade".
- **Live prices**: `useQuote` and the parts in `components/live/`. They show the published close first and stay readable when the source
  fails. Yahoo is unofficial, and Korean prices are about 20 minutes late: say so where a price is shown.
- **Long lists** load once from `public/data` through `lib/download.ts`; do not pass them as props.
- **Links**: `stockPath`, `industryPath` (`lib/links.ts`), `StockName`, `IndustryLink`.
- **Components**: use `packages/ui` (`@workspace/ui/components/*`). Add a missing one with `npx shadcn@latest add <name>` from
  `apps/web`. Do not hand-write tables, dialogs, tabs, selects or tooltips. App components live in `apps/web/components/<feature>/`.
  Server Components by default; a client component gets only the slice it needs, as serialisable props.
- **Charts**: lines over time and candles use TradingView Lightweight Charts through `components/charts/time-chart.tsx` (its logo stays:
  the licence asks for it); small multiples and marks are SVG. One value axis per plot, a colour belongs to one thing, two or more series
  have a legend, and every chart has a name, a text or table alternative and keyboard access.
- **Colors**: semantic tokens only (`bg-primary`, `text-muted-foreground`, `--chart-1..5`). Korean convention: **up = red (`text-up`),
  down = blue (`text-down`)**. Never `text-green-*` / `text-red-*`.
- **Numbers**: `tabular-nums` (global for `td`, `th`, `data`, `.num`); format through `lib/format.ts` and show the sign with `Signed`.
- **Patterns** (ui-pattern-atlas): KPIs as a `dl`; tables with `caption`, `th scope` and `aria-sort` sort buttons; a card list instead
  of a table below `md`; segmented control for 2–5 options; an `Empty` state for every filtered list.
- **Copy**: written for an investor who sees the site for the first time and has read neither code nor docs. Each line, table head and
  label must make sense alone. Periods are years ("2020~2023년"), never roles ("고른 기간", "그 뒤"). No invented names ("신호 묶음",
  "그 뒤 108위"); say what a thing is. A number says of what, when and against what. Statistics are put in words ("우연일 수 있습니다"),
  not as t, correlation or interval. A section description is one or two plain sentences ("-합니다"), or nothing when the title and table
  say it. Use the words investors use: 보유, 비중, 매수가, 리밸런싱일, 50일선, CAGR, MDD, RS; the last three are spelled out once per page.
  What a strategy bought and what came of it is told as Korean brokers print a model portfolio: 편입일, 편입가, 현재 수익률, 편출일, 실현 수익률,
  누적 수익률, 벤치마크, 기회비용; a label is a noun, never half a sentence ("첫 신호 때 샀다면"). Method notes go to docs; the page
  keeps only what changes how a number is read.
- **Accessibility**: semantic HTML, visible labels, keyboard reachable, `focus-visible` rings, works at 375px. Icons:
  `@tabler/icons-react`, `size-4` / `size-5`.

## Verification (before claiming a task is done)

```bash
uv run va check                              # pytest, npm test, lint, typecheck and build, at the same time
uv run va refresh --from export --to export  # rewrite the page models from gold and check them against the schemas
```

After a change to prices, scoring or accounts, rehearse the whole evening on live data as well (`docs/ARCHITECTURE.md`): a stand-in in a
test is only as true as its author's idea of the source.

`va refresh [--from STEP] [--to STEP]` runs the publish steps in the order of `refresh-daily.yml`; add a new step to both (enforced by
`tests/test_va.py`). For UI work also look at the page: 375px, dark mode, keyboard only, and with `/api/**` blocked.

## Working here

- One branch, `main`. The refresh bot commits to it every evening and at night: fetch and rebase before pushing. A push that touches
  `apps/web` or `packages` deploys production.
- Temporary files stay out of the repo. Secrets live in GitHub and Vercel; never print or commit `.env`.
