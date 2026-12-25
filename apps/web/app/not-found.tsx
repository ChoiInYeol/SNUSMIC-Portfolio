import Link from "next/link"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"

export default function NotFound() {
  return (
    <Empty className="border py-16">
      <EmptyHeader>
        <EmptyTitle>페이지를 찾을 수 없습니다</EmptyTitle>
        <EmptyDescription>주소를 확인해 주세요.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link href="/" className="text-sm underline underline-offset-4">첫 화면으로</Link>
      </EmptyContent>
    </Empty>
  )
}
