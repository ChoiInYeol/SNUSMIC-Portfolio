/**
 * A script that runs while the browser reads the HTML, before the first paint: it corrects what the server could not
 * know (next/dist/docs, "Preventing Flash"). On a later navigation React renders it as inert text.
 */
export function InlineScript({ html }: { html: string }) {
  return <script type={typeof window === "undefined" ? "text/javascript" : "text/plain"} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: html }} />
}
