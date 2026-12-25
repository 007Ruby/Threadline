import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { PaymentDetail, PaymentRow } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { PaymentsPage } from "./PaymentsPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const row = (overrides: Partial<PaymentRow> = {}): PaymentRow => ({
  id: "n1", month: "2026-11-01", month_label: "November 2026", asked: null, certified: null, paid: 0, status: "Statement due",
  stage: "statement_due", overdue: 0, refused: 0, due: { statement: "2026-12-07", ipc: null, payment: null }, no_tax_invoice: false,
  event_id: null, follow_up_item_id: null, ...overrides,
});
const detail = (overrides: Partial<PaymentDetail> = {}): PaymentDetail => ({
  ...row(), steps: [{ key: "statement_due", label: "Statement due", done: false, current: true }], deductions: [], refused_lines: [],
  trail: [], closed_on: null, ...overrides,
});

function show(rows: PaymentRow[], open?: PaymentDetail, extra: Record<string, unknown> = {}) {
  const api = stubApi({
    [`GET ${P}/payments/`]: { payments: rows, currency: "AED", overdue_total: 300000, refused_total: 150000, statement_date_confirmed: true },
    ...(open ? { [`GET ${P}/payments/${open.id}/`]: open } : {}),
    ...extra,
  });
  renderInProject(<PaymentsPage />, open ? `/payments?payment=${open.id}` : "/payments");
  return api;
}

test("one row per month, with the totals at the top", async () => {
  show([row(), row({ id: "o1", month_label: "October 2026", asked: 1000000, certified: 800000, status: "Certified, no tax invoice", no_tax_invoice: true })]);
  expect(await screen.findByText("AED 300,000")).toBeInTheDocument();
  expect(screen.getByText("AED 150,000")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "October 2026" })).toBeInTheDocument();
  expect(screen.getByText("No tax invoice")).toBeInTheDocument();
});

test("the statement is marked sent by hand", async () => {
  const api = show([row()], detail(), { [`POST ${P}/payments/n1/statement/`]: detail() });
  expect(await screen.findByText("Send the monthly statement.")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Amount asked (optional)"), "1000000");
  await userEvent.click(screen.getByRole("button", { name: "Mark the statement sent" }));
  expect(api.sent(`POST ${P}/payments/n1/statement/`)[0]).toMatchObject({ amount: "1000000" });
});

test("the IPC keeps deductions apart from refused work", async () => {
  const api = show([row()], detail({ stage: "waiting_ipc" }), { [`POST ${P}/payments/n1/ipc/`]: detail() });
  await userEvent.type(await screen.findByLabelText("Amount certified for payment"), "800000");
  await userEvent.click(screen.getByRole("button", { name: "Add a deduction" }));
  await userEvent.click(screen.getByRole("button", { name: "Add refused work" }));
  const amounts = screen.getAllByLabelText("Amount");
  await userEvent.type(amounts[0]!, "50000");
  await userEvent.type(amounts[1]!, "150000");
  await userEvent.click(screen.getByRole("button", { name: "Record the IPC" }));
  expect(api.sent(`POST ${P}/payments/n1/ipc/`)[0]).toMatchObject({
    certified_amount: "800000", lines: [{ kind: "retention", amount: "50000" }, { kind: "refused", amount: "150000" }],
  });
});

test("refused work can be accepted, asked again later, or taken to an event", async () => {
  show([row()], detail({ stage: "waiting_payment", certified: 800000, refused_lines: [{ id: "l1", amount: 150000, decision: "open", decision_label: "Not decided" }] }));
  expect(await screen.findByText("Refused by the Engineer: AED 150,000 (Not decided)")).toBeInTheDocument();
  for (const name of ["Accept it", "Ask again later", "Open an event"]) expect(screen.getByRole("button", { name })).toBeInTheDocument();
});

test("a part payment keeps it open; confirming paid needs the whole amount", async () => {
  show([row()], detail({ stage: "waiting_payment", certified: 800000, paid: 200000 }));
  expect(await screen.findByText("Certified AED 800,000, received AED 200,000.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Confirm it's paid" })).not.toBeInTheDocument();
});
