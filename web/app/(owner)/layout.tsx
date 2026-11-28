import { OwnerShell } from "@/components/owner/shell";

// The owner's book is behind a login and fetched in the browser, so there is no static shell to
// validate for instant navigation.
export const instant = false;

export default function OwnerLayout({ children }: LayoutProps<"/">) {
  return <OwnerShell>{children}</OwnerShell>;
}
