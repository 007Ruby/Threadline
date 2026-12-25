import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item, PaymentRow } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { CalendarPage } from "../CalendarPage";
import { EventDetailPage } from "../EventDetailPage";
import { ItemPlacement } from "./ItemPlacement";

const P = "/api/projects/p1";
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const payment = (overrides: Partial<PaymentRow>): PaymentRow => ({
  id: "o1", month: "2026-10-01", month_label: "October 2026", asked: null, certified: null, paid: 0, status: "Waiting for the IPC",
  stage: "waiting_ipc", overdue: 0, refused: 0, due: { statement: null, ipc: null, payment: null }, no_tax_invoice: false,
  event_id: null, file_id: "f1", follow_up_item_id: null, ...overrides,
});
const item: Item = {
  id: "i1", type: "email", title: "IPC 7", body: "", occurred_on: "2026-12-10", added_at: "", event_id: null, event_title: null, tab: "action", email: null, suggestion: null,
};

test("an email can be filed under a payment, and paid ones step aside", async () => {
  const api = stubApi({ [`POST ${P}/items/i1/link/`]: item });
  renderInProject(<ItemPlacement item={item} events={[]} payments={[payment({}), payment({ id: "s1", file_id: "f2", month_label: "August 2026", stage: "paid" })]} presetEventId={null} onDone={() => {}} />);
  const group = screen.getByRole("group", { name: "File under a payment" });
  expect(within(group).getAllByRole("checkbox")).toHaveLength(1);
  await userEvent.click(within(group).getByRole("checkbox", { name: "October 2026 payment" }));
  await userEvent.click(screen.getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/i1/link/`)).toEqual([{ event_ids: ["f1"], private: false }]);
});

function Where() {
  const { pathname, search } = useLocation();
  return <p>{pathname + search}</p>;
}

test("a link to a payment's record opens the payment at it", async () => {
  stubApi({ [`GET ${P}/events/f1/`]: { id: "f1", payment_id: "o1" } });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /><Route path="*" element={<Where />} /></Routes>, "/events/f1?item=i1");
  expect(await screen.findByText("/payments?payment=o1&item=i1")).toBeInTheDocument();
});

test("a payment's due date on the calendar opens the payment", async () => {
  vi.useFakeTimers({ now: new Date(2026, 11, 4), toFake: ["Date"] });
  stubApi({ [`GET ${P}/calendar/?month=2026-12`]: { "2026-12-12": { entries: [{ id: "o1-ipc", kind: "due", label: "Due: IPC, October", event_id: null, payment_id: "o1" }], items: [] } } });
  renderInProject(<CalendarPage />, "/calendar");
  expect(await screen.findByRole("link", { name: "Due: IPC, October" })).toHaveAttribute("href", "/payments?payment=o1");
});
