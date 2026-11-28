import { Suspense } from "react";
import { RecordScreen } from "./record";

export const metadata = { title: "Verified work record", robots: { index: false, follow: false } };

export default function RecordPage() {
  return (
    <Suspense>
      <RecordScreen />
    </Suspense>
  );
}
