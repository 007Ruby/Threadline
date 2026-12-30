import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractChanges as Changes } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { ContractPage } from "../ContractPage";
import { CheckUpload } from "./ContractUpload";

const C = "/api/projects/p1/contract";
const EVENT = { id: "e1", title: "Podium planters", link: "/events/e1" };
const CHANGES: Changes = {
  price: { original: 150000000, change: 310000, now: 150310000 }, completion: { original: "2027-10-31", days: 6, now: "2027-11-06" },
  confirmed: true, confirmed_by: "Ruby", suggested: {}, can_manage: true,
  work: [{ id: "w1", kind: "variation", label: "Variation order", number: "VO-07", title: "Podium planters", on: "2026-12-01", amount: 310000, days: 6, note: "", event: EVENT,
    record: { title: "Variation Order VO-07", date: "2026-12-01", quote: "VO-07 adds six planters for AED 310,000.", link: "/events/e1?item=i1" } }],
  terms: [{ id: "t1", title: "Amendment No. 1", on: "2026-12-08", event: EVENT, chunk_id: "k9", dates: [{ rule: "payment", label: "Payment", from: "56 days", to: "45 days", status: "suggested", quote: "within 45 days" }] }],
};
const TEXT = { parts: [{ id: "a", name: "General Conditions", precedence_rank: 1, chunks: [{ id: "k1", heading: "1.1 Works", clause_refs: ["1.1"], text: "The Works." }] }] };
const show = async (changes: Partial<Changes> = {}, route = "/contract") => {
  const api = stubApi({ [`GET ${C}/text/`]: TEXT, [`GET ${C}/`]: { parts: [], documents: [], can_manage: true }, [`GET ${C}/changes/`]: { ...CHANGES, ...changes }, [`POST ${C}/changes/`]: CHANGES });
  renderInProject(<ToastProvider><ContractPage /></ToastProvider>, route);
  return { api, section: within(await screen.findByRole("region", { name: "Changes to the contract" })) };
};
afterEach(() => vi.unstubAllGlobals());

test("the price and completion date show where they stand, and what was signed", async () => {
  const { section } = await show();
  expect(section.getByText("AED 150,310,000")).toBeInTheDocument();
  expect(section.getByText("AED 150,000,000 when signed")).toBeInTheDocument();
  expect(section.getByText(/6 days added/)).toBeInTheDocument();
  expect(screen.getByText(/Contract price: AED 150,310,000/)).toBeInTheDocument(); // Said at the top too, as the text is long.
});

test("each change says why, in the order's own words, with its event", async () => {
  const { section } = await show();
  const row = within(section.getByText("Variation order VO-07").closest("li")!);
  await userEvent.click(row.getByRole("button", { name: "Why?" }));
  expect(row.getByText("VO-07 adds six planters for AED 310,000.")).toBeInTheDocument();
  expect(row.getByRole("link", { name: "Open the event: Podium planters" })).toHaveAttribute("href", "/events/e1");
});

test("an amendment shows the times it would change, until a manager accepts them", async () => {
  const { section } = await show();
  const row = within(section.getByText("Amendment No. 1").closest("li")!);
  expect(row.getByText(/Payment: 56 days → 45 days/)).toBeInTheDocument();
  expect(row.getByRole("link", { name: "waiting for a manager to accept" })).toHaveAttribute("href", "/settings?tab=contract-dates");
});

test("what the contract says about its price is checked before anything is shown against it", async () => {
  const clause = { chunk_id: "k1", label: "14.1 Price", quote: "Contract Price of AED 150,000,000" };
  const { api, section } = await show({
    confirmed: false, price: { original: null, change: 0, now: null }, completion: { original: null, days: 0, now: null }, work: [], terms: [],
    suggested: { price: { value: 150000000, clause }, completion_on: { value: "2027-10-31", clause: { ...clause, quote: "31 October 2027" } } },
  });
  expect(section.getByLabelText("Price when signed")).toHaveValue(150000000);
  expect(section.getByText("Contract Price of AED 150,000,000")).toBeInTheDocument();
  await userEvent.click(section.getByRole("button", { name: "Yes, that's right" }));
  expect(api.sent(`POST ${C}/changes/`)).toEqual([{ price: "150000000", completion_on: "2027-10-31" }]);
});

test("someone who isn't a manager can read it but not change it", async () => {
  const { section } = await show({ can_manage: false });
  expect(section.queryByRole("button", { name: /amendment|Correct/ })).not.toBeInTheDocument();
});

test("an amendment can only be added once it's signed by both sides", async () => {
  const api = stubApi({ [`POST ${C}/uploads/v3/use/`]: undefined });
  renderInProject(<ToastProvider><CheckUpload check={{ id: "v3", file: "Amendment No. 1.pdf", uploaded_by: "", replaces: false, amendment: true, pages: 1, clauses: 1, words: 60, warnings: [], parts: [] }} /></ToastProvider>);
  expect(screen.getByRole("button", { name: "Add this amendment" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Signed on"), "2026-12-08");
  await userEvent.click(screen.getByRole("checkbox", { name: "Both sides have signed it" }));
  await userEvent.click(screen.getByRole("button", { name: "Add this amendment" }));
  expect(api.sent(`POST ${C}/uploads/v3/use/`)).toEqual([{ signed: true, signed_on: "2026-12-08" }]);
});
