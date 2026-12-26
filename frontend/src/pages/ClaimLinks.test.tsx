import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { PaymentDetail } from "../api/types";
import { ToastProvider } from "../app/Toast";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { PaymentsPage } from "./payments/PaymentsPage";

const P = "/api/projects/p1";
const CAME_FROM = { kind: "payment", title: "October 2026 payment", link: "/payments?payment=o1" };
const event = { id: "e9", title: "Refused work: October 2026 payment", description: "", occurred_on: null, status: "open", timeline: [], came_from: CAME_FROM };
const payment = {
  id: "o1", month: "2026-10-01", month_label: "October 2026", asked: 500000, certified: 400000, paid: 0, status: "Certified, no tax invoice", stage: "tax_invoice", overdue: 0, refused: 100000,
  due: { statement: null, ipc: null, payment: null }, no_tax_invoice: true, event_id: null, event_title: null, file_id: "f1", dates: { statement: "2026-11-14", statement_received: null, certified: "2026-12-12", invoice: null, paid: null },
  invoice_not_needed: false, deductions: [], refused_lines: [], timeline: [], closed_on: null,
  next: [{ id: "l1", kind: "refused", title: "What do you want to do about the AED 100,000 refused?", text: "", short: "", due_date: null, deadline_id: null, date_changed: false, why: null, waiting: false, line_id: "l1", payment: { id: "o1", title: "October payment", month: "October" } }],
} as unknown as PaymentDetail;
afterEach(() => vi.unstubAllGlobals());

function show(at: string, shownPayment = payment) {
  const none = (home: string) => ({ [`GET ${P}/${home}/drafts/`]: [], [`GET ${P}/${home}/published/`]: [] });
  const api = stubApi({
    [`GET ${P}/events/e9/`]: event, [`GET ${P}/events/e9/next/`]: { items: [], settled: [] }, ...none("events/e9"), ...none("payments/o1"),
    [`GET ${P}/payments/o1/`]: shownPayment, [`POST ${P}/payments/o1/refused/`]: { event_id: "e9" }, [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
  });
  renderInProject(<ToastProvider><Routes><Route path="/events/:eventId" element={<EventDetailPage />} /><Route path="/payments" element={<PaymentsPage />} /></Routes></ToastProvider>, at);
  return api;
}

test("claiming refused work opens the event, which says where it came from", async () => {
  const api = show("/payments?payment=o1");
  await userEvent.click(await screen.findByRole("button", { name: "Claim it" }));
  expect(await screen.findByRole("heading", { name: "Refused work: October 2026 payment" })).toBeInTheDocument();
  expect(api.sent(`POST ${P}/payments/o1/refused/`)).toEqual([{ line_id: "l1", decision: "event" }]);
  expect(screen.getByText("Came from the")).toHaveTextContent("Came from the October 2026 payment");
  expect(screen.getByRole("link", { name: "October 2026 payment" })).toHaveAttribute("href", "/payments?payment=o1");
});

test("the payment links to its claim", async () => {
  show("/payments?payment=o1", { ...payment, event_id: "e9", event_title: "Refused work: October 2026 payment" });
  expect(await screen.findByRole("link", { name: "Refused work: October 2026 payment" })).toHaveAttribute("href", "/events/e9");
});
