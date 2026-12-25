/** One colour scale for the map, the bars and the strips of years: grey at the KOSPI, red above it, blue below, full at `full` %p. */
export const strength = (gap: number, full: number) => Math.min(1, Math.abs(gap) / full) ** 0.7
/** How much of the text colour the grey takes. */
export const PLAIN = 0.45

/** For an element whose children use `shade`. */
export const GREY = { "--grey": `color-mix(in srgb, var(--muted-foreground) ${PLAIN * 100}%, var(--card))` } as React.CSSProperties
const mix = (gap: number, full: number, plain: string) => `color-mix(in srgb, var(${gap > 0 ? "--up" : "--down"}) ${Math.round(strength(gap, full) * 100)}%, var(${plain}))`
/** For small marks, which have to be seen at zero too. */
export const shade = (gap: number, full: number) => mix(gap, full, "--grey")
/** For cells in a row, which fade into the page at zero. */
export const heat = (gap: number, full: number) => mix(gap, full, "--muted")

/** Where a scale ends: nine in ten of the values lie within it, the rest get its strongest colour. */
export function fullOf(values: number[]): number {
  const sizes = values.map(Math.abs).sort((a, b) => a - b), most = sizes[Math.ceil(0.9 * (sizes.length - 1))] ?? 0
  return [1, 2, 5, 10, 15, 20, 30, 40, 50, 60, 80].find((end) => end >= most) ?? 100
}
