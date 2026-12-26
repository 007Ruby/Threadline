import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { NextStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { Step } from "../event/EventNext";

const P = "/api/projects/p1";
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const rfi = (overrides: Partial<NextStep> = {}): NextStep => ({
  id: "n1", kind: "answer", title: "Waiting for an answer", text: "“RFI-29” went out on 3 December, 23 days ago.", due_date: null, deadline_id: null,
  date_changed: false, why: null, waiting: true, holder: "engineer", issue_id: "i1", follow_up_item_id: null, reminded: false,
  chase: { sent_id: "s1", title: "RFI-29", sent_on: "2026-12-03", remind_on: null, target: null }, ...overrides,
});
const show = (step: NextStep) => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true }, [`PATCH ${P}/sent/s1/`]: {} });
  renderInProject(<ToastProvider><Step step={step} home="events/e1" /></ToastProvider>);
  return api;
};

test("with no deadline you can still follow up, and nothing says late", async () => {
  show(rfi());
  await userEvent.click(screen.getByRole("button", { name: "Write a follow-up" }));
  expect(screen.getByLabelText("Your follow-up")).toHaveValue("We refer to “RFI-29”, sent on 3 December 2026. We have not yet received a reply.\n\nPlease let us have it, or tell us when we can expect it.");
  expect(screen.queryByText(/late/)).not.toBeInTheDocument();
});

test("your own email is answered instead", () => {
  show(rfi({ follow_up_item_id: "m1" }));
  expect(screen.getByRole("link", { name: "Write a follow-up" })).toHaveAttribute("href", "/?item=m1");
});

test("you pick the day it comes back, and can clear it", async () => {
  const api = show(rfi());
  await userEvent.click(screen.getByRole("button", { name: "Remind me" }));
  await userEvent.type(screen.getByLabelText("Bring this up on Today from"), "2027-01-05");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`PATCH ${P}/sent/s1/`)).toEqual([{ chase_on: "2027-01-05" }]);
});

test("a reminder already set can be changed or cleared", async () => {
  const api = show(rfi({ chase: { ...rfi().chase!, remind_on: "2027-01-05" } }));
  expect(screen.getByText("Reminder set for 5 January 2027.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Change reminder" }));
  await userEvent.click(screen.getByRole("button", { name: "No reminder" }));
  expect(api.sent(`PATCH ${P}/sent/s1/`)).toEqual([{ chase_on: null }]);
});

test("a target says whose it is, and that the contract gives none", () => {
  show(rfi({ reminded: true, chase: { ...rfi().chase!, target: { on: "2026-12-17", days: 14, basis: "calendar", by: "Ruby" } } }));
  expect(screen.getByText("Your own target: 17 December, set by Ruby. The contract gives no number of days.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Write a follow-up" })).toHaveClass("btn-primary");
});
