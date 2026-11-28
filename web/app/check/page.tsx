import { Suspense } from "react";
import { CheckScreen } from "./check";

export const metadata = { title: "Check a receipt code" };

export default function CheckPage() {
  return (
    <Suspense>
      <CheckScreen />
    </Suspense>
  );
}
