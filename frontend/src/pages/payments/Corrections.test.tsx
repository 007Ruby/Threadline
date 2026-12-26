import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { PaymentDetail, TimelineEntry } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { PaymentsPage } from "./PaymentsPage";

const P = "/api/projects/p1/payments/o1/";
afterEach(() => vi.unstubAllGlobals());

const entry = (overrides: Partial<TimelineEntry>): TimelineEntry => ({ id: "x", kind: "sent", date: "2026-11-14", title: "", body: "", responds_to_id: null, status: null, ...overrides });
const sentAs = (kind: string, label: string) => ({ sent_id: `${kind}1`, document_kind: kind, document_label: label, received_on: null, method: "Email", recipient: "" });
const TIMELINE = [
  entry({ id: "r1", kind: "receipt", date: "2026-12-16", title: "AED 1,000,000.00 received" }),
  entry({ id: "i1", date: "2026-12-12", title: "Tax invoice", sent_as: sentAs("invoice", "Tax invoice") }),
  entry({ id: "c1", kind: "milestone", milestone_kind: "certified", date: "2026-12-10", title: "Certified" }),
  entry({ id: "s1", title: "Interim Statement No. 7", sent_as: sentAs("statement", "Statement") }),
];
const payment = {
  id: "o1", month: "2026-10-01", month_label: "October 2026", number: 7, asked: 4850000, certified: 3920000, paid: 1000000, owed: 4116000, status: "Part paid", stage: "waiting_payment",
  overdue: 0, refused: 0, due: { statement: null, ipc: null, payment: null }, no_tax_invoice: false, event_id: "e9", event_title: "Refused work: October 2026 payment", file_id: "f1",
  dates: { statement: "2026-11-14", statement_received: "2026-11-16", certified: "2026-12-10", invoice: "2026-12-12", paid: null }, invoice_not_needed: false,
  invoice: { number: "TI-007", amount: 4116000, suggested: 4116000 }, receipts: [{ id: "r1", amount: 1000000, on: "2026-12-16" }],
  deductions: [{ id: "d1", kind: "retention", label: "Retention", amount: 100000 }], refused_lines: [{ id: "l1", amount: 830000, decision: "event", decision_label: "Pursued in an event" }],
  timeline: TIMELINE, next: [], closed_on: null,
} as unknown as PaymentDetail;

async function openRow(name: RegExp, answers: Record<string, unknown> = {}) {
  const api = stubApi({ [`GET ${P}`]: payment, [`GET ${P}drafts/`]: [], [`GET ${P}published/`]: [], "GET /api/projects/p1/contract-dates/": { dates: [], can_edit: true }, ...answers });
  renderInProject(<ToastProvider><PaymentsPage /></ToastProvider>, "/payments?payment=o1");
  await userEvent.click(await screen.findByRole("button", { name }));
  return api;
}

test("the payment has no money section of its own", async () => {
  await openRow(/Certified/);
  expect(screen.queryByRole("heading", { name: "The money" })).not.toBeInTheDocument();
});

test("the IPC shows what was certified and left out, and where the claim for it is", async () => {
  const api = await openRow(/Milestone Certified/, { [`POST ${P}ipc/`]: payment });
  expect(screen.getByText("AED 830,000")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Refused work: October 2026 payment" })).toHaveAttribute("href", "/events/e9");
  expect(screen.queryByRole("button", { name: "Correct date" })).not.toBeInTheDocument(); // Its date is part of the IPC.
  await userEvent.click(screen.getByRole("button", { name: "Change the IPC" }));
  const amount = screen.getByLabelText("Amount certified");
  await userEvent.clear(amount);
  await userEvent.type(amount, "3950000");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(api.sent(`POST ${P}ipc/`)[0]).toMatchObject({ certified_on: "2026-12-10", certified_amount: "3950000" });
});

test("the statement's amount and dates are corrected on its own row", async () => {
  const api = await openRow(/Interim Statement No. 7/, { [`POST ${P}statement-change/`]: payment });
  await userEvent.click(screen.getByRole("button", { name: "Change the statement" }));
  const form = screen.getByRole("form", { name: "Change the statement" });
  await userEvent.clear(within(form).getByLabelText("Received by the Engineer"));
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}statement-change/`)).toEqual([{ amount: "4850000", sent_on: "2026-11-14", received_on: null }]);
});

test("the tax invoice says its number, total and VAT", async () => {
  await openRow(/Tax invoice sent Tax invoice/);
  expect(screen.getByText("No. TI-007, for AED 4,116,000, including AED 196,000 VAT.")).toBeInTheDocument();
});

test("money recorded by mistake can be taken off", async () => {
  const api = await openRow(/AED 1,000,000.00 received/, { [`DELETE ${P}receipts/r1/`]: null });
  await userEvent.click(screen.getByRole("button", { name: "Change the money received" }));
  await userEvent.click(screen.getByRole("button", { name: "This money didn't arrive. Take it off." }));
  expect(api.sent(`DELETE ${P}receipts/r1/`)).toHaveLength(1);
});
