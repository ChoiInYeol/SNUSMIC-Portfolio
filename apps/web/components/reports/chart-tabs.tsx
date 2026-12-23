import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@workspace/ui/components/tabs"

/** A chart and the same numbers as a table, whose first column names the row. `title` is its heading, or a legend. */
export function ChartTabs({ title, caption, head, rows, children }: { title: React.ReactNode; caption: string; head: string[]; rows: [string, ...React.ReactNode[]][]; children: React.ReactNode }) {
  return (
    <Tabs defaultValue="chart" className="min-w-0 gap-3">
      <div className="flex items-center justify-between gap-3">
        {typeof title === "string" ? <h3 className="text-sm font-semibold">{title}</h3> : title}
        <TabsList className="h-7 shrink-0">
          <TabsTrigger value="chart">그래프</TabsTrigger>
          <TabsTrigger value="table">표</TabsTrigger>
        </TabsList>
      </div>
      <TabsContent value="chart">{children}</TabsContent>
      <TabsContent value="table">
        <div className="max-h-80 overflow-y-auto rounded-xl border">
          <Table>
            <TableCaption className="sr-only">{caption}</TableCaption>
            <TableHeader><TableRow>{head.map((h, i) => <TableHead key={h} scope="col" className={i ? "text-right" : undefined}>{h}</TableHead>)}</TableRow></TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row[0]}>
                  <TableHead scope="row" className="font-medium">{row[0]}</TableHead>
                  {row.slice(1).map((cell, i) => <TableCell key={head[i + 1]} className="text-right">{cell}</TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </TabsContent>
    </Tabs>
  )
}
