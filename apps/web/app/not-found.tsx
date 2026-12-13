import Link from "next/link"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"

export default function NotFound() {
  return (
    <Empty className="border py-16">
      <EmptyHeader>
        <EmptyTitle>없는 페이지입니다</EmptyTitle>
        <EmptyDescription>주소가 바뀌었을 수 있습니다. 개요, 학회, 통계, 전략 네 페이지만 있습니다.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link href="/" className="text-sm underline underline-offset-4">개요로 가기</Link>
      </EmptyContent>
    </Empty>
  )
}
