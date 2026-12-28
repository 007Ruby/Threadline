import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { PaymentDetail, PaymentRow, PaymentStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { PaymentsPage } from "./PaymentsPage";

const P = "/api/projects/p1";
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const row = (overrides: Partial<PaymentRow> = {}): PaymentRow => ({
  id: "o1", month: "2026-10-01", month_label: "October 2026", asked: 4850000, certified: 3920000, paid: 0, status: "Certified, no tax invoice",
  stage: "tax_invoice", overdue: 0, refused: 930000, due: { statement: "2026-11-07", ipc: "2026-12-12", payment: "2027-01-09" }, no_tax_invoice: true,
  event_id: null, file_id: "f1", follow_up_item_id: "m1",
  health: { certification: { state: "early", days: -2, due: "2026-12-14", on: "2026-12-12" }, payment: { state: "waiting", days: -16, due: "2027-01-11", on: null } }, ...overrides,
});
const next = (overrides: Partial<PaymentStep> = {}): PaymentStep => ({
  id: "s1", kind: "invoice", title: "Send the tax invoice", text: "No invoice is on file yet.", short: "October needs a tax invoice", due_date: null, deadline_id: null,
  date_changed: false, why: null, waiting: false, payment: { id: "o1", title: "October payment", month: "October" }, ...overrides,
});
const detail = (overrides: Partial<PaymentDetail> = {}): PaymentDetail => ({
  ...row(), dates: { statement: "2026-11-14", statement_received: null, certified: "2026-12-10", invoice: null, paid: null }, invoice_not_needed: false,
  event_title: null, deductions: [], refused_lines: [], timeline: [], next: [], closed_on: null, ...overrides,
});

function open(payment: PaymentDetail, extra: Record<string, unknown> = {}) {
  const api = stubApi({
    [`GET ${P}/payments/o1/`]: payment, [`GET ${P}/payments/o1/drafts/`]: [], [`GET ${P}/payments/o1/published/`]: [],
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true }, ...extra,
  });
  renderInProject(<ToastProvider><PaymentsPage /></ToastProvider>, "/payments?payment=o1");
  return api;
}
const list = (rows: PaymentRow[], steps: unknown[] = [], extra: Record<string, unknown> = {}, totals = { overdue_total: 2400000, refused_total: 930000 }) => {
  const api = stubApi({ [`GET ${P}/payments/`]: { payments: rows, currency: "AED", next: steps, ...totals }, ...extra });
  renderInProject(<PaymentsPage />, "/payments");
  return api;
};

test("the list opens with one sentence, what needs you, then every month", async () => {
  list(
    [row(), row({ id: "a1", month: "2026-08-01", stage: "waiting_payment", overdue: 2400000, due: { statement: null, ipc: null, payment: "2026-11-02" }, no_tax_invoice: false,
      health: { certification: { state: "late", days: 5, due: "2026-10-05", on: "2026-10-10" }, payment: { state: "still_late", days: 54, due: "2026-11-02", on: null } } }),
      row({ id: "s1", month: "2025-09-01", stage: "waiting_ipc", certified: null, due: { statement: null, ipc: "2027-01-05", payment: null },
        health: { certification: { state: "waiting", days: 23, due: null, on: null }, payment: { state: "not_started", days: null, due: null, on: null } } })],
    [{ ...next({ id: "x", short: "August payment", due_date: "2026-11-02", payment: { id: "a1", title: "August payment", month: "August" } }), more: 0 }, { ...next(), more: 1 }],
  );
  expect(await screen.findByText(/is overdue, and the Engineer has refused/)).toHaveTextContent("AED 2,400,000 is overdue, and the Engineer has refused AED 930,000.");
  const box = screen.getByRole("region", { name: "What's next" });
  expect(within(box).getByRole("heading", { name: "August payment 54 days late" })).toBeInTheDocument();
  expect(within(box).getByRole("link", { name: "Open October" })).toHaveAttribute("href", "/payments?payment=o1");
  expect(screen.getByRole("row", { name: "Oct 2026 4,850,000 3,920,000 0 2 days early Certified 12 Dec 2026 Due in 16 days By 11 Jan 2027, no tax invoice yet" })).toBeInTheDocument();
  expect(screen.getByRole("row", { name: /^Aug 2026 .* 5 days late Certified 10 Oct 2026 54 days late Was due 2 Nov 2026$/ })).toBeInTheDocument();
  expect(screen.getByRole("row", { name: "Sep 2025 4,850,000 Not yet Not yet Sent 23 days ago The contract gives no deadline Waiting for the IPC" })).toBeInTheDocument();
});

test("nothing overdue or refused is said plainly", async () => {
  list([row()], [], {}, { overdue_total: 0, refused_total: 0 });
  expect(await screen.findByText("Nothing is overdue, and nothing has been refused.")).toBeInTheDocument();
  expect(screen.getByText("Nothing needed right now. Payments that need you will show here.")).toBeInTheDocument();
});

test("an earlier month can be added", async () => {
  const api = list([row()], [], { [`POST ${P}/payments/`]: row({ id: "m1" }) });
  await userEvent.click(await screen.findByRole("button", { name: "Add" }));
  await userEvent.type(screen.getByLabelText("Month the work was done"), "2026-03");
  await userEvent.click(screen.getByRole("button", { name: "Add this month" }));
  expect(api.sent(`POST ${P}/payments/`)).toEqual([{ month: "2026-03-01" }]);
});

test("a payment shows how far it's got, in a sentence and four steps", async () => {
  open(detail({ deductions: [{ id: "d1", kind: "retention", label: "Retention", amount: 100000 }], refused_lines: [{ id: "l1", amount: 830000, decision: "event", decision_label: "Event opened" }], event_id: "e9", event_title: "Refused work: October 2026 payment" }));
  expect(await screen.findByRole("heading", { name: "October payment" })).toBeInTheDocument();
  expect(screen.getByText("You asked for AED 4,850,000. The Engineer certified AED 3,920,000.")).toBeInTheDocument();
  const steps = screen.getByRole("list", { name: "How far this payment has got" });
  expect(within(steps).getAllByRole("listitem").map((step) => step.textContent)).toEqual([
    "IPA sent ?14 November Done.", "Certified ?10 December Done.", "Tax invoice ?Not sent yet Not done.", "Paid ?Due 9 January 2027 Not done.",
  ]);
});

test("the tax invoice is marked sent, or not needed with undo", async () => {
  const api = open(detail({ invoice: { number: "", amount: null, suggested: 4116000 }, next: [next()] }), { [`POST ${P}/payments/o1/invoice/`]: {}, [`POST ${P}/payments/o1/invoice-needed/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "I've sent it" }));
  expect(screen.getByText("That's AED 3,920,000 certified plus AED 196,000 VAT. Change it if your invoice says something else.")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Invoice number (optional)"), "TI-007");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/payments/o1/invoice/`)).toEqual([{ sent_on: "2026-12-26", number: "TI-007", amount: "4116000" }]);
  await userEvent.click(screen.getByRole("button", { name: "Not needed" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/payments/o1/invoice-needed/`)).toEqual([{ needed: false }, { needed: true }]);
});

test("the IPA is marked sent by hand", async () => {
  const api = open(detail({ next: [next({ kind: "statement", title: "Send the IPA" })] }), { [`POST ${P}/payments/o1/statement/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "I've sent it" }));
  await userEvent.type(screen.getByLabelText("Amount asked for (optional)"), "1000000");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/payments/o1/statement/`)[0]).toMatchObject({ sent_on: "2026-12-26", amount: "1000000" });
});

test("the IPC keeps deductions apart from refused work", async () => {
  const api = open(detail({ certified: null, next: [next({ kind: "ipc" })] }), { [`POST ${P}/payments/o1/ipc/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Record the IPC" }));
  await userEvent.type(screen.getByLabelText("Amount certified"), "800000");
  await userEvent.click(screen.getByRole("button", { name: "Add a deduction" }));
  expect(screen.getByLabelText("Amount deducted")).toHaveValue(4050000); // All that's left, until you say otherwise.
  await userEvent.clear(screen.getByLabelText("Amount deducted"));
  await userEvent.type(screen.getByLabelText("Amount deducted"), "50000");
  await userEvent.click(screen.getByRole("button", { name: "Add refused work" }));
  await userEvent.click(screen.getByRole("button", { name: "Save the IPC" }));
  expect(api.sent(`POST ${P}/payments/o1/ipc/`)[0]).toMatchObject({
    certified_amount: "800000", lines: [{ kind: "retention", amount: "50000" }, { kind: "refused", amount: "4000000" }],
  });
});

test("late money leads with a follow-up, and money received is recorded", async () => {
  const api = open(detail({ next: [next({ kind: "money", subject: "AED 2,400,000", due_date: "2026-11-02", follow_up_item_id: "m1", chase: { sent_id: "s1", title: "Claim", sent_on: "2026-11-03", remind_on: null, target: null } })] }), { [`POST ${P}/payments/o1/received/`]: {} });
  expect(await screen.findByRole("heading", { name: "AED 2,400,000, 54 days late" })).toHaveClass("due-text");
  expect(screen.getByRole("link", { name: "Ask for overdue payment" })).toHaveAttribute("href", "/?item=m1");
  await userEvent.click(screen.getByRole("button", { name: "Record money received" }));
  await userEvent.type(screen.getByLabelText("Amount received"), "200000");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/payments/o1/received/`)).toEqual([{ received_on: "2026-12-26", amount: "200000" }]);
});

test("the date moves when the Engineer received the IPA later", async () => {
  const api = open(detail({ why: { counted_from: "statement_received" }, next: [next({ kind: "money", subject: "AED 1", due_date: "2027-01-09" })] }), { [`POST ${P}/payments/o1/statement-received/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Change date" }));
  const day = screen.getByLabelText("The Engineer received the IPA on");
  expect(day).toHaveValue("2026-11-14");
  await userEvent.clear(day);
  await userEvent.type(day, "2026-11-16");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/payments/o1/statement-received/`)).toEqual([{ received_on: "2026-11-16" }]);
});

test("refused work is asked again, claimed or accepted, and can be undone", async () => {
  const api = open(detail({ next: [next({ kind: "refused", title: "What do you want to do about the AED 930,000 refused?", line_id: "l1" })] }), { [`POST ${P}/payments/o1/refused/`]: {} });
  expect(await screen.findByRole("button", { name: "Claim it" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Accept it" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/payments/o1/refused/`)).toEqual([{ line_id: "l1", decision: "accepted" }, { line_id: "l1", decision: "open" }]);
});

test("asking the Engineer why work was left out gives a message to copy", async () => {
  open(detail({ next: [next({ kind: "refused", title: "What do you want to do about it?", line_id: "l1", ask_why: { item_id: null, text: "Please tell us why." } })] }));
  await userEvent.click(await screen.findByRole("button", { name: "Ask why" }));
  expect(screen.getByLabelText("Your follow-up")).toHaveValue("Please tell us why.");
});

test("the IPA lists what belongs in it, each with a link", async () => {
  open(detail({ next: [next({ kind: "statement", title: "Send the IPA", remember: [{ text: "Include the AED 40,000 left out of October's IPC.", payment: { id: "o9", title: "October payment", month: "October" } }] })] }));
  const list = await screen.findByRole("list", { name: "Remember" });
  expect(list).toHaveTextContent("Include the AED 40,000 left out of October's IPC.");
  expect(within(list).getByRole("link", { name: "Open October" })).toHaveAttribute("href", "/payments?payment=o9");
});

test("interest is put in the IPA or left out, with the clause to read", async () => {
  const api = open(detail({ next: [next({ kind: "interest", title: "Ask for interest on what was paid late?", late_ids: ["o2"], clause: { chunk_id: "k8", label: "Conditions, 14.8", quote: "interest on late payment" } })] }), { [`POST ${P}/payments/o1/interest/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "See the clause" }));
  expect(screen.getByRole("link", { name: "Conditions, 14.8" })).toHaveAttribute("href", "/contract?chunk=k8&quote=interest%20on%20late%20payment");
  await userEvent.click(screen.getByRole("button", { name: "Don't ask" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/payments/o1/interest/`)).toEqual([{ late_ids: ["o2"], included: false }, { late_ids: ["o2"], included: null }]);
});

test("a claim is offered only when it's late", async () => {
  const api = open(detail({ next: [next({ kind: "ipc", title: "Waiting for the Engineer's IPC", due_date: "2026-11-02", can_claim: true })] }), { [`POST ${P}/payments/o1/claim-late/`]: { event_id: "e5" } });
  await userEvent.click(await screen.findByRole("button", { name: "Start a claim" }));
  expect(api.sent(`POST ${P}/payments/o1/claim-late/`)).toHaveLength(1);
});

test("both serious notices are always there, with nothing due and nothing late", async () => {
  open(detail());
  expect(await screen.findByRole("button", { name: "Notice of suspension" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Notice of termination" })).toBeInTheDocument();
  expect(within(screen.getByRole("region", { name: "What's next" })).queryByText(/suspension|termination/)).not.toBeInTheDocument();
});

test("its emails and notes are on the thread, and can be marked as payment documents", async () => {
  open(detail({ timeline: [{ id: "m1", kind: "email", direction: "sent", party: "Layla Nasser <l@engineer.example>", date: "2026-11-14", title: "Interim Statement No. 7", body: "Attached.", responds_to_id: null, status: null, files: [] }] }));
  await userEvent.click(await screen.findByRole("button", { name: /14 November · Sent to Layla Nasser Interim Statement No. 7/ }));
  await userEvent.click(screen.getByRole("button", { name: "Mark as an IPA or invoice" }));
  expect(within(screen.getByLabelText("What it was")).getAllByRole("option").map((option) => option.textContent)).toContain("Tax invoice");
});

test("Undo is still offered once the question has left the page", async () => {
  let decided = false;
  const question = next({ kind: "refused", title: "What do you want to do about it?", line_id: "l1" });
  open(detail(), {
    [`GET ${P}/payments/o1/`]: () => detail({ next: decided ? [] : [question] }),
    [`POST ${P}/payments/o1/refused/`]: () => { decided = true; return {}; },
  });
  await userEvent.click(await screen.findByRole("button", { name: "Accept it" }));
  expect(await screen.findByText(/^Nothing needed right now/)).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: "Undo" })).toBeInTheDocument();
});

test("a shortfall is explained in one press, or line by line", async () => {
  const api = open(
    detail({ deductions: [{ id: "d1", kind: "retention", label: "Retention", amount: 392000 }], next: [next({ kind: "unexplained", title: "Why wasn't AED 538,000 certified?" })] }),
    { [`POST ${P}/payments/o1/explain/`]: {} },
  );
  await userEvent.click(await screen.findByRole("button", { name: "The Engineer refused it" }));
  expect(api.sent(`POST ${P}/payments/o1/explain/`)).toEqual([{ kind: "refused" }]);
  await userEvent.click(screen.getByRole("button", { name: "Several reasons" }));
  expect(screen.getByLabelText("Amount certified")).toHaveValue(3920000); // What's recorded, ready to change.
  expect(screen.getByLabelText("Amount deducted")).toHaveValue(392000);
});

test("money agreed on a claim is marked as in the IPA, with undo", async () => {
  const api = open(detail({ next: [next({ kind: "agreed", title: "Include the AED 145,000 agreed for “Gate 4 detour”", issue_id: "i9", event_id: "e4" })] }), { [`POST ${P}/payments/o1/agreed/`]: {} });
  expect(await screen.findByRole("link", { name: "Open the event" })).toHaveAttribute("href", "/events/e4");
  await userEvent.click(screen.getByRole("button", { name: "It's in this IPA" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/payments/o1/agreed/`)).toEqual([{ issue_id: "i9", included: true }, { issue_id: "i9", included: false }]);
});

test("a payment goes by its month and its IPC number", async () => {
  open(detail({ number: 7 }));
  expect(await screen.findByText("IPA and IPC No. 7")).toBeInTheDocument();
});
