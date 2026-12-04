import { Suspense } from "react";
import { RefinerScreen } from "./refiner";

export const metadata = { title: "Refiner's report", robots: { index: false, follow: false } };

export default function RefinerPage() {
  return (
    <Suspense>
      <RefinerScreen />
    </Suspense>
  );
}
