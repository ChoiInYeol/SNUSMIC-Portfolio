/** One colour scale for the map and the lines: grey at the index, red above it, blue below, full at 15%p. */
export const FULL = 15
/** How much of the text colour the grey takes. */
export const PLAIN = 0.45
export const strength = (lead: number) => Math.min(1, Math.abs(lead) / FULL) ** 0.7

/** For an element whose children use `shade`. */
export const GREY = { "--grey": `color-mix(in srgb, var(--muted-foreground) ${PLAIN * 100}%, var(--card))` } as React.CSSProperties
export const shade = (lead: number) => `color-mix(in srgb, var(${lead > 0 ? "--up" : "--down"}) ${Math.round(strength(lead) * 100)}%, var(--grey))`
