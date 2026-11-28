import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { LossCard } from "@/components/parchi/loss-card";
import { ParchiSlip, type SlipData } from "@/components/parchi/slip";
import { GramsInput } from "@/components/ui/field";
import { LangProvider } from "@/lib/i18n";
import type { Loss } from "@/lib/types";

const slip: SlipData = {
  shopName: "Sharma Jewellers", karigarName: "Ramesh", jobNo: 8, receiptId: "HGH-0008-48", item: "haar", karat: 22,
  fineness: 916, issuedMg: 62_400, fineMg: 57_158, wastageBp: 800, labourPaise: 2_500_000, dueDate: "2026-12-05",
  issuedAt: "2026-11-28T09:31:00.000000Z", issueCode: "FC5B-25FF", confirmed: false, confirmedAt: null,
  confirmCode: null, disputed: false,
};

const loss: Loss = {
  basis: "gross", job_fineness: 916, issued_mg: 62_400, piece_net_mg: 52_310, scrap_mg: 2_940, dust_mg: 538,
  returned_mg: 55_788, actual_loss_mg: 6_612, wastage_bp: 800, agreed_wastage_mg: 4_992, excess_mg: 1_620,
  excess_fine_mg: 1_484, excess_value_paise: 1_994_706, rate_paise_per_g: 1_231_300, rate_karat: 22,
  rate_date: "2026-11-17", rate_source: "IBJA", tolerance_mg: 20, verdict: "red", dust_unrefined: true, flags: [],
  note: "1.620 g more than the agreed wastage is unexplained.",
};

describe("ParchiSlip", () => {
  it("shows the handover, both sides, and the receipt code", () => {
    render(<ParchiSlip d={slip} lang="en" />);
    expect(screen.getByText("Sharma Jewellers")).toBeTruthy();
    expect(screen.getByText("#8")).toBeTruthy();
    expect(screen.getByText("FC5B-25FF")).toBeTruthy();
    expect(screen.getByText("Waiting for him")).toBeTruthy();
    expect(screen.getByText(/4\.992 g/)).toBeTruthy(); // wastage allowance
    expect(document.querySelector('[data-state="waiting"]')).toBeTruthy();
  });

  it("stamps the karigar's seal once he confirms", () => {
    render(<ParchiSlip d={{ ...slip, confirmed: true, confirmedAt: "2026-11-28T09:33:00.000000Z", confirmCode: "ED0B-FCBC" }} lang="hi" />);
    expect(screen.getByText("पक्का किया")).toBeTruthy();
    expect(screen.getByText("ED0B-FCBC")).toBeTruthy();
    expect(document.querySelectorAll('[data-state="done"]').length).toBe(2);
  });
});

describe("LossCard", () => {
  it("shows the slide 6 numbers and asks, never accuses", () => {
    render(<LangProvider><LossCard loss={loss} lang="en" /></LangProvider>);
    expect(screen.getByText("₹19,947")).toBeTruthy();
    expect(screen.getByText("Worth a conversation")).toBeTruthy();
    expect(screen.getByText(/IBJA/)).toBeTruthy();
    expect(screen.getByText(/Dust not refined yet/)).toBeTruthy();
    expect(screen.getByText(loss.note!)).toBeTruthy();
  });

  it("green when within the agreed wastage", () => {
    render(<LangProvider><LossCard loss={{ ...loss, excess_mg: -200, excess_value_paise: 0, verdict: "green" }} lang="en" /></LangProvider>);
    expect(screen.getByText("Within agreed wastage")).toBeTruthy();
    expect(screen.queryByText("₹0")).toBeNull();
  });
});

describe("GramsInput", () => {
  function Harness() {
    const [v, setV] = useState("");
    return <GramsInput value={v} onChange={setV} id="w" />;
  }

  it("accepts at most three decimals and nothing but digits", () => {
    render(<Harness />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "62.4" } });
    expect(input.value).toBe("62.4");
    fireEvent.change(input, { target: { value: "62.4001" } });
    expect(input.value).toBe("62.4");
    fireEvent.change(input, { target: { value: "62.4ab" } });
    expect(input.value).toBe("62.4");
    expect(input.getAttribute("inputmode")).toBe("decimal");
  });
});
