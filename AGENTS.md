# AGENTS.md: Verdict Archive

Rules for AI coding agents (Codex, Claude Code, Cursor) working in this repo.
`CLAUDE.md` imports this file; edit rules here only. Background: `docs/ARCHITECTURE.md`, `docs/DATA-LAYERS.md`.

## Shape

- **Pipeline (Python 3.12, `uv`)**: `scripts/` collects reports, transcribes, scores, backtests and writes files.
  There is no runtime database.
- **Data lake (`data/`)**: `bronze/` raw and append-only, `silver/` validated, `gold/` aggregates
  (`reports/`, `strategy/`, `signals/`, `portfolio/`, `market/`, `ops/`). Every path comes from `scripts/lake.py`;
  never spell `data/...` literals in scripts.
- **Serving**: `scripts/export_web.py` is the only writer of `apps/web/data/{reports,clubs,stats,strategy,trend,market,stocks,lab,overfit,ideas,factory,growth}.json`:
  one page-shaped model per file, built from gold. Display names (clubs, strategies, families) live in
  `scripts/strategy_catalog.py`.
- **Web (monorepo: npm workspaces + turbo)**:
  - `apps/web`: Next.js 16 App Router, React 19. Pages: `/` (today), `/ideas`, `/portfolio`, `/strategy`, `/strategy/trend`, `/strategy/growth`, `/lab`, `/lab/factory`, `/market`,
    `/reports`, `/clubs` (+ `/clubs/[club]`), `/stats`, `/stocks/[ticker]` (rendered on first visit). Two request handlers: `/api/cron/[job]` (refresh, stops), `/api/telegram/webhook`.
  - `packages/ui`: shadcn components (style `ui-sdk-mira`, built on `@ui-sdk/react`), theme tokens in
    `src/styles/globals.css`, recharts.
  - Next 16 differs from older versions: read `node_modules/next/dist/docs/` before using an API you are unsure
    of. `params` is a Promise; `PageProps<"/route">` comes from `next typegen`.

## Data contract

1. Python writers are the source of truth. Each serving file carries `schema_version`. Changing a field means
   updating `export_web.py`, `apps/web/lib/schemas.ts` and the pages that read it in the same change.
2. The web reads data only through `apps/web/lib/data.ts` (server-only), which zod-parses every file.
   Invalid data must fail `next build`; never `as`-cast JSON.
3. Never hand-edit generated files (`data/gold/**`, `apps/web/data/**`). Rerun the writer.
4. `data/gold/signals/{date}.json`, `data/gold/portfolio/ideas/{date}.json`, `data/gold/market/report_trials.jsonl` and `data/bronze/**` are append-only records; never rewrite or delete them.
5. No look-ahead: a signal or score uses only data available at its `as_of` date.
6. Add a page or a field only for something a reader uses. Delete what nothing reads.
7. A new trading idea is a file in `strategies/`, not a new engine (docs/ALPHA-FACTORY.md). Every setting tried is recorded; a rule
   thought of after seeing the results carries `made` and is judged only on later days.
8. Large price tables are column stores (parquet) read lazily with polars, only the columns and rows needed; day-by-day
   simulations run compiled (numba). Load once, then try many settings. A faster path must reproduce the old numbers.

## Frontend rules

- Components: use `packages/ui` (`@workspace/ui/components/*`). Add a missing one with
  `npx shadcn@latest add <name>` run from `apps/web` (it installs into `packages/ui`); check the docs with the
  shadcn skill or MCP first. Do not hand-write tables, dialogs, tabs, selects or tooltips. A custom component
  needs a reason (e.g. `segmented-control.tsx`: the base has no shadcn wrapper).
- App components live in `apps/web/components/`; feature folders for page-specific pieces (`strategy/`, `charts/`).
- Server Components by default. A client component gets only the slice it needs, and only serialisable props:
  never pass functions (formatters live inside the client component, selected by a string prop).
- Colors: semantic tokens only (`bg-primary`, `text-muted-foreground`, `bg-highlight`, `bg-chart-1..5`).
  Korean market convention: **up = red (`text-up`), down = blue (`text-down`)**. Never `text-green-*` / `text-red-*`.
  Chart series colors are `var(--chart-N)` assigned in a fixed order; chart config keys are positional (`s0`, `s1`),
  because strategy keys may hold characters (such as `+`) that are not valid in CSS variable names.
- Numbers: `tabular-nums` (applied globally to `td`, `th`, `data`, `.num`); format through `apps/web/lib/format.ts`
  and show the sign with `Signed`.
- Patterns (ui-pattern-atlas): KPIs as a `dl`; tables with `caption`, `th scope`, row headers and `aria-sort`
  sort buttons; card list instead of a table below `md`; segmented control for 2–5 options; an `Empty` state for
  every filtered list; charts as `figure` with a text summary and a legend.
- Copy: a section description is one or two plain sentences ("-합니다"), or nothing when the title and table say it.
  Titles are nouns, not questions or metaphors. Use the words investors use: 매수 후보, 매수 대기, 손절가, 매수가, CAGR,
  MDD, RS, 동일 비중. Method notes go to docs; the page keeps only what changes how a number is read (백테스트, 생존 편향).
- Icons: `@tabler/icons-react`, `size-4` / `size-5`.
- Accessibility: semantic HTML, visible labels, keyboard reachable, `focus-visible` rings, works at 375px.

## Verification (before claiming a task is done)

```bash
uv run scripts/va.py check    # pytest, npm test, lint, typecheck, build (zod-parses apps/web/data)
```

Pipeline entry point: `scripts/va.py` (Typer). `va refresh [--from STEP] [--to STEP]` runs the publish steps in the
order of `refresh-daily.yml`; add a new step to both (enforced by `tests/test_va.py`).

For UI work also check 375px width, dark mode and keyboard-only navigation.
