import { Suspense } from "react";
import { Skeleton } from "@/components/ui/primitives";
import { ReturnScreen } from "./return-form";

export const metadata = { title: "Return and loss check" };

export default function ReturnPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <ReturnScreen />
    </Suspense>
  );
}
