import { Suspense } from "react";
import { Skeleton } from "@/components/ui/primitives";
import { JobsScreen } from "./jobs-list";

export const metadata = { title: "Jobs" };

export default function JobsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96" />}>
      <JobsScreen />
    </Suspense>
  );
}
