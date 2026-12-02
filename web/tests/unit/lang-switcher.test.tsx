import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LangToggle } from "@/components/owner/shell";
import { LangProvider, useT } from "@/lib/i18n";

vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

function Probe() {
  const { t } = useT();
  return <p data-testid="p">{t("nav.today")}</p>;
}
const app = () => render(<LangProvider><LangToggle /><Probe /></LangProvider>);

describe("language switcher", () => {
  beforeEach(() => window.localStorage.clear());
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it("offers the four languages, each in its own script", () => {
    app();
    expect([...screen.getByRole("combobox", { name: "Language" }).querySelectorAll("option")].map((o) => o.textContent))
      .toEqual(["English", "ಕನ್ನಡ", "हिंदी", "తెలుగు"]);
  });

  it("switches the page, sets <html lang> and remembers the choice", () => {
    app();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "kn" } });
    expect(screen.getByTestId("p").textContent).toBe("ಇಂದು");
    expect(document.documentElement.lang).toBe("kn");
    expect(window.localStorage.getItem("hgh-lang")).toBe("kn");
  });

  it("restores a saved language on the next visit, and ignores a bad one", () => {
    window.localStorage.setItem("hgh-lang", "te");
    app();
    expect(screen.getByTestId("p").textContent).toBe("ఈ రోజు");
    cleanup();
    window.localStorage.setItem("hgh-lang", "xx");
    app();
    expect(screen.getByTestId("p").textContent).toBe("Today");
  });

  it("still switches when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    app();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "hi" } });
    expect(screen.getByTestId("p").textContent).toBe("आज");
  });
});
