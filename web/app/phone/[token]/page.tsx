import { Suspense } from "react";
import { PhoneScreen } from "./phone";

export const metadata = { title: "Karigar phone (demo)", robots: { index: false } };

export default function PhonePage() {
  return (
    <Suspense>
      <PhoneScreen />
    </Suspense>
  );
}
