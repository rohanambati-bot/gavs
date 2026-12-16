import { describe, expect, it } from "vitest";
import { displayIndianMobile, normalizeIndianMobile } from "@/lib/indian-mobile";

describe("Indian mobile numbers", () => {
  it.each([
    "9876543210", "09876543210", "919876543210", "+919876543210", "+91 98765 43210",
    "+91 98765-43210", "98765-43210", "(+91) 98765 43210", "(98765).43210", "[98765] 43210",
  ])("normalizes %s for display and submission", (raw) => {
    const number = normalizeIndianMobile(raw);
    expect(number).toBe("+919876543210");
    expect(displayIndianMobile(number!)).toBe("+91 98765 43210");
  });

  it.each(["987654321", "5876543210", "98ABC43210", "+91 11 2345 6789", "++919876543210"])(
    "rejects %s",
    (raw) => expect(normalizeIndianMobile(raw)).toBeNull(),
  );
});
