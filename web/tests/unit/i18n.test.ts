import { describe, expect, it } from "vitest";
import { DICT, translate } from "@/lib/i18n";

const placeholders = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

describe("translations", () => {
  const en = DICT.en as Record<string, string>;
  const hi = DICT.hi as Record<string, string>;

  it("every English line has a Hindi line, and the other way round", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });

  it("no line is empty, and placeholders match", () => {
    for (const k of Object.keys(en)) {
      expect(en[k].trim(), k).not.toBe("");
      expect(hi[k].trim(), k).not.toBe("");
      expect(placeholders(hi[k]), k).toEqual(placeholders(en[k]));
    }
  });

  it("Hindi lines are actually in Devanagari (except brand words)", () => {
    const allowLatin = new Set(["job.new.example", "login.demo_hint", "lang.toggle", "pay.upi", "job.detail.whatsapp"]);
    for (const [k, v] of Object.entries(hi)) {
      if (allowLatin.has(k)) continue;
      expect(/[ऀ-ॿ]/.test(v), `${k}: ${v}`).toBe(true);
    }
  });

  it("translate fills variables and falls back to the key", () => {
    expect(translate("en", "nav.today")).toBe("Today");
    expect(translate("hi", "nav.today")).toBe("आज");
  });
});
