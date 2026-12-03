import { describe, expect, it } from "vitest";
import {
  daysBetween, dueLabel, fmtDate, fmtTime, formatMg, formatPaise, formatRate, gramsToMg, indianGroup, isGrams, itemName, pct,
} from "@/lib/format";

describe("weights", () => {
  it("shows three decimals, like the scale", () => {
    expect(formatMg(62_400)).toBe("62.400 g");
    expect(formatMg(538)).toBe("0.538 g");
    expect(formatMg(1_620, { signed: true })).toBe("+1.620 g");
    expect(formatMg(-1_620)).toBe("−1.620 g");
    expect(formatMg(null)).toBe("—");
    expect(formatMg(62_400, { unit: false })).toBe("62.400");
  });

  it("parses typed weights exactly, with Devanagari digits", () => {
    expect(gramsToMg("62.4")).toBe(62_400);
    expect(gramsToMg("52.310")).toBe(52_310);
    expect(gramsToMg("६२.४")).toBe(62_400);
    expect(gramsToMg("0.538")).toBe(538);
    expect(gramsToMg("62.4001")).toBeNull();
    expect(gramsToMg("-1")).toBeNull();
    expect(gramsToMg("abc")).toBeNull();
    expect(isGrams("0", { allowZero: false })).toBe(false);
  });
});

describe("money", () => {
  it("uses Indian grouping and matches the backend's rounding", () => {
    expect(formatPaise(1_994_706)).toBe("₹19,947");
    expect(formatPaise(6_156_500)).toBe("₹61,565");
    expect(formatPaise(610_000_000)).toBe("₹61,00,000");
    expect(formatPaise(1_994_706, { exact: true })).toBe("₹19,947.06");
    expect(formatPaise(50)).toBe("₹1");
    expect(formatPaise(49)).toBe("₹0");
    expect(formatPaise(-505_294)).toBe("−₹5,053");
    expect(indianGroup(12_34_56_789)).toBe("12,34,56,789");
    expect(formatRate(1_231_300)).toBe("₹12,313/g");
    expect(formatRate(1_344_180)).toBe("₹13,441.80/g");
  });

  it("percent from basis points", () => {
    expect(pct(800)).toBe("8%");
    expect(pct(725)).toBe("7.25%");
    expect(pct(650)).toBe("6.5%");
  });
});

describe("dates", () => {
  it("speaks dates in either language", () => {
    expect(fmtDate("2026-12-05", "en")).toBe("5 Dec");
    expect(fmtDate("2026-12-05", "hi")).toBe("5 दिसंबर");
    expect(fmtDate("2026-12-05", "en", true)).toBe("Sat, 5 Dec");
    expect(fmtDate(null)).toBe("—");
  });

  it("shows Indian time for UTC timestamps", () => {
    expect(fmtTime("2026-11-28T09:31:00.000000Z")).toBe("3:01 pm");
    expect(fmtTime("2026-11-28T18:45:00.000000Z")).toBe("12:15 am");
  });

  it("due labels", () => {
    expect(daysBetween("2026-11-28", "2026-12-05")).toBe(7);
    expect(dueLabel("2026-11-28", "2026-11-28")).toBe("today");
    expect(dueLabel("2026-11-29", "2026-11-28", "hi")).toBe("कल");
    expect(dueLabel("2026-11-25", "2026-11-28")).toBe("3 days late");
  });

  it("item names", () => {
    expect(itemName("haar", "hi")).toBe("हार");
    expect(itemName("haar", "en")).toBe("Necklace");
    expect(itemName("unknown")).toBe("unknown");
  });
});

describe("numbers and dates stay Latin in Kannada and Telugu", () => {
  it("dates use Latin digits with a native month, money groups as en-IN, grams keep 3 decimals", () => {
    expect(fmtDate("2026-12-05", "kn")).toMatch(/^5 \S+$/);
    expect(fmtDate("2026-12-05", "te")).toMatch(/^5 \S+$/);
    expect(formatPaise(1994700)).toBe("₹19,947");
    expect(formatMg(1620)).toContain("1.620");
  });
});
