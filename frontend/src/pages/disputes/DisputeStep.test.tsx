import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { EventDetail, NextStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { EventNext } from "../event/EventNext";

const P = "/api/projects/p1";
const I = `${P}/issues/i1`;
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const base: NextStep = {
  id: "n1", kind: "in_dispute", title: "In dispute since 25 November", text: "Threadline doesn't track dispute deadlines.", due_date: null, deadline_id: null, date_changed: false, why: null, waiting: true, issue_id: "i1",
};
const show = async (step: NextStep) => {
  const api = stubApi({
    [`GET ${P}/events/e1/next/`]: { items: [step], settled: [] }, ...Object.fromEntries(["dispute", "undispute", "settle", "reopen"].map((action) => [`POST ${I}/${action}/`, {}])),
  });
  renderInProject(<ToastProvider><EventNext event={{ id: "e1", status: "open" } as EventDetail} onClose={() => {}} /></ToastProvider>);
  await screen.findByRole("article");
  return api;
};
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("a rejection can be accepted, chased or marked as in dispute, which can be undone", async () => {
  const chase = { sent_id: "s1", title: "Claim", sent_on: "2026-11-03", remind_on: null, target: null };
  const api = await show({ ...base, kind: "rejected", title: "The Engineer rejected your claim. What now?", waiting: false, chase });
  expect(screen.getByRole("button", { name: "Write a follow-up" })).toBeInTheDocument();
  await press("Mark as in dispute");
  await userEvent.type(screen.getByLabelText("Note, if you want one"), "Al Reem Legal");
  await userEvent.click(screen.getAllByRole("button", { name: "Mark as in dispute" })[1]!);
  await press("Undo");
  await press("Accept it");
  expect(api.sent(`POST ${I}/dispute/`)).toEqual([{ on_date: "2026-12-26", note: "Al Reem Legal" }]);
  expect(api.sent(`POST ${I}/undispute/`)).toHaveLength(1);
  expect(api.sent(`POST ${I}/settle/`)).toEqual([{ outcome: "rejection_accepted" }]);
});

test("the last day to challenge leads when the contract sets one", async () => {
  await show({ ...base, kind: "rejected", title: "The Engineer rejected your claim. What now?", waiting: false, due_date: "2026-12-30", deadline_id: "d1" });
  expect(screen.getByRole("heading", { name: "Challenge the rejection, due in 4 days" })).toBeInTheDocument();
});

test("in dispute, the only thing to do is say how it ended", async () => {
  const api = await show(base);
  expect(screen.queryByRole("button", { name: "Why?" })).not.toBeInTheDocument();
  await press("It's ended");
  await press("We won");
  await userEvent.type(screen.getByLabelText("Extra days"), "9");
  await press("Save how it ended");
  expect(api.sent(`POST ${I}/settle/`)).toEqual([{ outcome: "dispute_won", agreed_days: "9", agreed_amount: null, on_date: "2026-12-26" }]);
});
