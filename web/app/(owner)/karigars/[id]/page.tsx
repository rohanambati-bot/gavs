import { Suspense } from "react";
import { Skeleton } from "@/components/ui/primitives";
import { KarigarScreen } from "./karigar";

export default function KarigarPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96" />}>
      <KarigarScreen />
    </Suspense>
  );
}
