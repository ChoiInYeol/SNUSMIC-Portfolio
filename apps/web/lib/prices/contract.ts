import { z } from "zod"

const num = z.number().finite()

/** What /api/quotes answers: the latest price per key, with the day's path in a few points. */
export const QuoteSchema = z.object({
  price: num,
  previous: num.nullable(), // the close before this session
  at: z.number().int(), // the last trade, seconds since 1970
  day: z.array(num), // this session, every 15 minutes
})
export type Quote = z.infer<typeof QuoteSchema>
export const QuotesSchema = z.object({ quotes: z.record(z.string(), QuoteSchema) })

/** What /api/prices/[ticker] answers: daily bars adjusted for splits, oldest first, as columns. The last bar may be a session in progress. */
export const HistorySchema = z.object({
  ticker: z.string(),
  name: z.string().nullable(), // as the source calls it: the bot shows it for a code the site does not know
  currency: z.string(),
  price: num,
  previous: num.nullable(),
  at: z.number().int(),
  day: z.array(z.number().int()), // days since 1970-01-01, on the exchange's calendar
  open: z.array(num), high: z.array(num), low: z.array(num), close: z.array(num), volume: z.array(num),
})
export type History = z.infer<typeof HistorySchema>
