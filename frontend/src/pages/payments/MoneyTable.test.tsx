import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { PaymentDetail } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { MoneyTable } from "./MoneyTable";

const P = "/api/projects/p1/payments/o1";
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const payment = {
  id: "o1", asked: 4850000, certified: 3920000, paid: 1000000, event_id: null, event_title: null,
  dates: { statement: "2026-11-14", statement_received: null, certified: "2026-12-10", invoice: null, paid: null },
  deductions: [{ id: "d1", kind: "retention", label: "Retention", amount: 400000 }],
  refused_lines: [{ id: "l1", amount: 530000, decision: "accepted", decision_label: "Accepted" }],
  receipts: [{ id: "r1", amount: 1000000, on: "2026-12-16" }],
} as unknown as PaymentDetail;

test("every figure is there, with a way to change the ones that were typed", () => {
  stubApi({});
  renderInProject(<MoneyTable payment={payment} />);
  expect(screen.getByRole("row", { name: /^Still to come AED 2,920,000/ })).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: /^Change/ }).map((button) => button.getAttribute("aria-label"))).toEqual([
    "Change what you asked for", "Change the IPC", "Change the money received 16 December",
  ]);
});

test("the statement's amount and dates are corrected together", async () => {
  const api = stubApi({ [`POST ${P}/statement-change/`]: {} });
  renderInProject(<MoneyTable payment={payment} />);
  await userEvent.click(screen.getByRole("button", { name: "Change what you asked for" }));
  await userEvent.type(screen.getByLabelText("Received by the Engineer"), "2026-11-16");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/statement-change/`)).toEqual([{ amount: "4850000", sent_on: "2026-11-14", received_on: "2026-11-16" }]);
});

test("the IPC opens as it was recorded, and can be taken off", async () => {
  const api = stubApi({ [`POST ${P}/ipc/`]: {}, [`POST ${P}/ipc-remove/`]: {} });
  renderInProject(<MoneyTable payment={payment} />);
  await userEvent.click(screen.getByRole("button", { name: "Change the IPC" }));
  expect(screen.getByLabelText("Amount deducted")).toHaveValue(400000);
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(api.sent(`POST ${P}/ipc/`)[0]).toEqual({ certified_on: "2026-12-10", certified_amount: "3920000", lines: [{ kind: "retention", amount: "400000" }, { kind: "refused", amount: "530000" }] });
  await userEvent.click(screen.getByRole("button", { name: "Change the IPC" }));
  await userEvent.click(screen.getByRole("button", { name: "This IPC isn't for this month. Take it off." }));
  expect(api.sent(`POST ${P}/ipc-remove/`)).toHaveLength(1);
});

test("money received is corrected or taken off", async () => {
  const api = stubApi({ [`PATCH ${P}/receipts/r1/`]: undefined, [`DELETE ${P}/receipts/r1/`]: undefined });
  renderInProject(<MoneyTable payment={payment} />);
  await userEvent.click(screen.getByRole("button", { name: "Change the money received 16 December" }));
  await userEvent.clear(screen.getByLabelText("Amount received"));
  await userEvent.type(screen.getByLabelText("Amount received"), "900000");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`PATCH ${P}/receipts/r1/`)).toEqual([{ received_on: "2026-12-16", amount: "900000" }]);
  await userEvent.click(screen.getByRole("button", { name: "Change the money received 16 December" }));
  await userEvent.click(screen.getByRole("button", { name: "This money didn't arrive. Take it off." }));
  expect(api.sent(`DELETE ${P}/receipts/r1/`)).toHaveLength(1);
});

test("VAT is on its own line, and what's still to come includes it", async () => {
  const api = stubApi({ [`POST ${P}/invoice/`]: {} });
  renderInProject(<MoneyTable payment={{ ...payment, owed: 4116000, dates: { ...payment.dates, invoice: "2026-12-12" }, invoice: { number: "TI-007", amount: 4116000, suggested: 4116000 } }} />);
  expect(screen.getByRole("row", { name: /^VAT AED 196,000/ })).toBeInTheDocument();
  expect(screen.getByRole("row", { name: /^Tax invoice TI-007 .*AED 4,116,000/ })).toBeInTheDocument();
  expect(screen.getByRole("row", { name: /^Still to come AED 3,116,000/ })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Change the tax invoice" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/invoice/`)).toEqual([{ sent_on: "2026-12-12", number: "TI-007", amount: "4116000" }]);
});
