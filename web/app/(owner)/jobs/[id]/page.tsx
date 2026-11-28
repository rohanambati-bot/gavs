import { Suspense } from "react";
import { Skeleton } from "@/components/ui/primitives";
import { JobScreen } from "./job";

export default function JobPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <JobScreen />
    </Suspense>
  );
}
