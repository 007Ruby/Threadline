import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { EventDetail, NextStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { EventNext } from "../event/EventNext";
import { DisputeThread } from "./DisputeStep";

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

const clause = { chunk_id: "c1", label: "PC-20.6", quote: "settled amicably" };
const dispute = (stage: NextStep["stage"], overrides: Partial<NextStep> = {}): NextStep => ({
  id: "n1", kind: "dispute", stage: stage!, title: "A step", text: "", due_date: null, deadline_id: null, date_changed: false, why: null, waiting: false, issue_id: "i1", final: "arbitration", clause, ...overrides,
});
const show = async (step: NextStep) => {
  const api = stubApi({
    [`GET ${P}/events/e1/next/`]: { items: [step], settled: [] }, ...Object.fromEntries(["dispute", "undispute", "dispute-step", "settle", "reopen"].map((action) => [`POST ${I}/${action}/`, {}])),
  });
  renderInProject(<ToastProvider><EventNext event={{ id: "e1", status: "open" } as EventDetail} onClose={() => {}} /></ToastProvider>);
  await screen.findByRole("article");
  return api;
};
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("a rejection can be disputed, chased or accepted, and disputing it can be undone", async () => {
  const chase = { sent_id: "s1", title: "Claim", sent_on: "2026-11-03", remind_on: null, target: null };
  const { stage: _, ...rejected } = dispute("raise", { kind: "rejected", title: "The Engineer rejected your claim. What now?", chase });
  const api = await show(rejected);
  expect(screen.getByRole("button", { name: "Write a follow-up" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Remind me" })).toBeInTheDocument();
  await press("Dispute it");
  await press("Undo");
  await press("Accept it");
  expect(api.sent(`POST ${I}/dispute/`)).toHaveLength(1);
  expect(api.sent(`POST ${I}/undispute/`)).toHaveLength(1);
  expect(api.sent(`POST ${I}/settle/`)).toEqual([{ outcome: "rejection_accepted" }]);
});

test("each step says to get legal advice, and links to the contract's clause", async () => {
  const api = await show(dispute("raise"));
  expect(screen.getByText("A dispute can have serious consequences. Get legal advice before each step.")).toBeInTheDocument();
  await press("Why?");
  expect(screen.getByRole("link", { name: "PC-20.6" })).toHaveAttribute("href", "/contract?chunk=c1&quote=settled%20amicably");
  await press("I've raised it");
  await press("Save");
  expect(api.sent(`POST ${I}/dispute-step/`)).toEqual([{ step: "raised", on_date: "2026-12-26" }]);
});

test("a decision is recorded, or objected to when none came in time", async () => {
  const api = await show(dispute("decision", { overdue: true }));
  await press("They've decided");
  await press("Save");
  await press("I've objected, as none came");
  await press("Save");
  expect(api.sent(`POST ${I}/dispute-step/`).map((body) => (body as { step: string }).step)).toEqual(["decided", "objected"]);
});

test("a decision you accept ends the dispute, with what you got", async () => {
  const api = await show(dispute("object"));
  expect(screen.getByRole("button", { name: "Object to it" })).toBeInTheDocument();
  await press("Accept it");
  await userEvent.type(screen.getByLabelText("Extra days"), "9");
  await press("Save how it ended");
  expect(api.sent(`POST ${I}/settle/`)).toEqual([{ outcome: "dispute_ended", agreed_days: "9", agreed_amount: null, on_date: "2026-12-26" }]);
});

test("talks lead to wherever this contract says", async () => {
  const api = await show(dispute("talks", { final: "court" }));
  expect(screen.getByRole("button", { name: "We've settled it" })).toBeInTheDocument();
  await press("It's gone to court");
  await press("Save");
  expect(api.sent(`POST ${I}/dispute-step/`)).toEqual([{ step: "final", on_date: "2026-12-26" }]);
});

test("the thread shows how far it's got", () => {
  renderInProject(<DisputeThread dispute={{ clause, steps: [
    { key: "raised", label: "Dispute raised", done: true, on: "2026-12-14", due: null }, { key: "talks", label: "Settlement talks", done: false, on: null, due: "2027-01-13" }, { key: "final", label: "Arbitration", done: false, on: null, due: null },
  ] }} />);
  const steps = within(screen.getByRole("list", { name: "How far this dispute has got" })).getAllByRole("listitem").map((step) => step.textContent);
  expect(steps[0]).toContain("14 December");
  expect(steps[1]).toContain("Until 13 January 2027");
  expect(steps[2]).toContain("Not yet");
});
