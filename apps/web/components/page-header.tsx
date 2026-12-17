export function PageHeader({ title, description, meta }: { title: string; description?: React.ReactNode; meta?: React.ReactNode }) {
  return (
    <header className="mb-8 flex flex-col gap-2 border-b pb-6">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
      {description && <p className="max-w-3xl text-sm/relaxed break-keep text-pretty text-muted-foreground">{description}</p>}
      {meta && <p className="text-xs text-muted-foreground">{meta}</p>}
    </header>
  )
}
