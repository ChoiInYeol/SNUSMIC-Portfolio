"use client"

import * as React from "react"
import * as SegmentedControlPrimitive from "@ui-sdk/react/segmented-control"
import { cn } from "cn"

// The shadcn registry has no segmented control for the ui-sdk base yet; this styles the ui-sdk primitive.
function SegmentedControl({
  className,
  children,
  ...props
}: Omit<React.ComponentProps<typeof SegmentedControlPrimitive.SegmentedControl>, "children"> & {
  children?: React.ReactNode
}) {
  return (
    <SegmentedControlPrimitive.SegmentedControl
      className={cn(
        "relative isolate inline-flex w-fit items-center gap-0.5 rounded-lg bg-muted p-0.5 text-xs",
        className
      )}
      {...props}
    >
      <SegmentedControlPrimitive.SegmentedControlIndicator className="absolute top-(--segmented-control-indicator-top) left-(--segmented-control-indicator-left) -z-10 h-(--segmented-control-indicator-height) w-(--segmented-control-indicator-width) rounded-md bg-background shadow-sm ring-1 ring-border transition-all duration-200 not-data-visible:hidden data-[activation-direction=none]:transition-none" />
      {children}
    </SegmentedControlPrimitive.SegmentedControl>
  )
}

function SegmentedControlItem({
  className,
  ...props
}: React.ComponentProps<typeof SegmentedControlPrimitive.SegmentedControlItem>) {
  return (
    <SegmentedControlPrimitive.SegmentedControlItem
      className={cn(
        "h-6 rounded-md px-2.5 font-medium whitespace-nowrap text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 data-checked:text-foreground data-checked:font-semibold data-disabled:pointer-events-none data-disabled:opacity-50",
        className
      )}
      {...props}
    />
  )
}

export { SegmentedControl, SegmentedControlItem }
