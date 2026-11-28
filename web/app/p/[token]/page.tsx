import { Suspense } from "react";
import { ParchiScreen } from "./parchi";

export const metadata = { title: "Digital parchi", robots: { index: false, follow: false } };

export default function ParchiPage() {
  return (
    <Suspense>
      <ParchiScreen />
    </Suspense>
  );
}
