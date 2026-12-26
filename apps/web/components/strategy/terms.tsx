/** Names and what they mean, side by side where there is room. */
export const Terms = ({ rows }: { rows: readonly (readonly [name: string, text: string])[] }) => (
  <dl className="grid max-w-4xl gap-x-8 gap-y-3 text-sm/relaxed sm:grid-cols-[6.5rem_1fr]">
    {rows.map(([name, text]) => <div key={name} className="contents"><dt className="font-medium">{name}</dt><dd className="text-pretty text-muted-foreground max-sm:-mt-2.5">{text}</dd></div>)}
  </dl>
)
