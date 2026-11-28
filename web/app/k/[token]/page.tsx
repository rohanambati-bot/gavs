import { Suspense } from "react";
import { KarigarHome } from "./home";

export const metadata = { title: "My hisab", robots: { index: false, follow: false } };

export default function KarigarPage() {
  return (
    <Suspense>
      <KarigarHome />
    </Suspense>
  );
}
