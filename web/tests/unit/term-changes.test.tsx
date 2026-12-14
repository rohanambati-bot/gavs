import { fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TermChanges, termRows } from "@/components/parchi/term-changes";
import { LangProvider } from "@/lib/i18n";
import type { TermChange } from "@/lib/types";

const pending: TermChange = {
  seq: 81, kind: "correction", status: "pending", approvals: { owner: 81, karigar: null },
  reason: "Scale checked again", payload: { target_seq: 60, changes: { piece_mg: 59000, labour_paise: 150000 } },
  before: { piece_mg: 60000, labour_paise: 250000 },
};
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("replacement terms", () => {
  it("shows readable current and proposed values and submits the exact worker decision", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response("{}", { headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetch);
    const changed = vi.fn();
    render(<LangProvider><TermChanges changes={[pending]} endpoint="/api/p/private/term-change" worker onChanged={changed} /></LangProvider>);
    expect(screen.getByText("60.000 g")).toBeTruthy();
    expect(screen.getByText("59.000 g")).toBeTruthy();
    expect(screen.getByText("Current terms stay effective until both sides approve.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Approve replacement" }));
    await waitFor(() => expect(changed).toHaveBeenCalledOnce());
    expect(fetch.mock.calls[0][0]).toBe("/api/p/private/term-change");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ proposal_seq: 81, approve: true });
  });
  it("offers owner cancellation and no repeated decision for rejected terms", () => {
    const view = render(<LangProvider><TermChanges changes={[pending]} endpoint="/api/jobs/j/term-change" onChanged={() => {}} /></LangProvider>);
    expect(screen.queryByRole("button", { name: "Approve replacement" })).toBeNull();
    expect(screen.getByRole("button", { name: "Cancel proposal" })).toBeTruthy();
    view.rerender(<LangProvider><TermChanges changes={[{ ...pending, status: "rejected" }]} endpoint="/api/jobs/j/term-change" onChanged={() => {}} /></LangProvider>);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Rejected. This proposal cannot take effect.")).toBeTruthy();
  });
  it("refuses approval when the old record is missing or a proposed field is unknown", () => {
    expect(termRows({ ...pending, before: undefined })).toEqual([]);
    expect(termRows({ ...pending, payload: { changes: { unsafe: 1 } } })).toEqual([]);
    render(<LangProvider><TermChanges changes={[{ ...pending, before: undefined }]} endpoint="/api/p/private/term-change" worker onChanged={() => {}} /></LangProvider>);
    expect((screen.getByRole("button", { name: "Approve replacement" }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("shows the previous and proposed item names and allows worker approval", () => {
    const change = { ...pending, before: { item: "haar" }, payload: { target_seq: 60, changes: { item: "anguthi" } } } satisfies TermChange;
    expect(termRows(change)).toEqual([{ field: "item", before: "haar", after: "anguthi" }]);
    render(<LangProvider><TermChanges changes={[change]} endpoint="/api/p/private/term-change" worker onChanged={() => {}} /></LangProvider>);
    expect(screen.getByText("Necklace")).toBeTruthy();
    expect(screen.getByText("Ring")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Approve replacement" }) as HTMLButtonElement).disabled).toBe(false);
    expect(termRows({ ...change, payload: { changes: { item: 1 } } })).toEqual([]);
  });
  it("compares the target entry rather than the total and keeps an unrefined assay explicit", () => {
    const own = { ...pending, before: undefined, payload: { target_seq: 4, changes: { gross_mg: 2000 } }, basis: { issues: [{ seq: 1, gross_mg: 60000, fineness: 916 }, { seq: 4, gross_mg: 3000, fineness: 916 }] } } satisfies TermChange;
    expect(termRows(own)).toEqual([{ field: "gross_mg", before: 3000, after: 2000 }]);
    expect(termRows({ ...pending, before: { dust_recovered_fine_mg: null }, payload: { changes: { dust_recovered_fine_mg: 410 } } })).toEqual([{ field: "dust_recovered_fine_mg", before: null, after: 410 }]);
  });
});
