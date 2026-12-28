import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { EventDetail, NextStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { EventNext, NOTHING_NEXT } from "./EventNext";

const P = "/api/projects/p1";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const step = (overrides: Partial<NextStep> = {}): NextStep => ({
  id: "n1", kind: "write", title: "Send the fully detailed claim", subject: "Fully detailed claim", text: "Your notice went out on 6 December.",
  due_date: "2027-01-15", deadline_id: "d1", date_changed: false, waiting: false, issue_id: "i1", document: "claim", progress: { state: "new" },
  decline: { label: "Not needed", action: "claim", body: { wants_claim: false } },
  why: {
    clause: { chunk_id: "k1", label: "Sub-Clause 20.1", quote: "within 42 days after the Contractor became aware" },
    record: { item_id: "m1", title: "Groundwater at -4.2 m", date: "2026-12-04", link: "/events/e1?item=m1" },
    start: "2026-12-04", start_label: "becoming aware", days: 42, basis: "calendar", due: "2027-01-15", origin: "contract",
    started: "", entered_by: null, target_by: null, changed: null, accepted_by: null, reason: "", place: { title: "Groundwater", link: "/events/e1" },
  },
  ...overrides,
});

function show(items: NextStep[], extra: Record<string, unknown> = {}, settled: unknown[] = []) {
  const onClose = vi.fn();
  const api = stubApi({
    [`GET ${P}/events/e1/next/`]: { items, settled },
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`PATCH ${P}/deadlines/d1/`]: {},
    ...extra,
  });
  renderInProject(
    <ToastProvider>
      <Routes>
        <Route path="/events/e1" element={<EventNext event={{ id: "e1", status: "open" } as EventDetail} onClose={onClose} />} />
        <Route path="/drafts/:id" element={<p>Draft page</p>} />
      </Routes>
    </ToastProvider>,
    "/events/e1",
  );
  return { api, onClose };
}

test("the box is always there, even with nothing to say", async () => {
  show([]);
  const box = screen.getByRole("region", { name: "What's next" });
  expect(await within(box).findByText(NOTHING_NEXT)).toBeInTheDocument();
});

test("a claim says how long is left and opens the draft", async () => {
  const { api } = show([step()], { [`POST ${P}/events/e1/drafts/`]: { id: "dr1" } });
  expect(await screen.findByRole("heading", { name: "Fully detailed claim due in 20 days" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Write the claim" }));
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "claim" }]);
  expect(await screen.findByText("Draft page")).toBeInTheDocument();
});

test("a draft you've started is continued, not written again", async () => {
  show([step({ progress: { state: "draft", draft_id: "dr7" } })]);
  expect(await screen.findByRole("link", { name: "Continue the claim" })).toHaveAttribute("href", "/drafts/dr7");
  expect(screen.queryByRole("button", { name: "Write the claim" })).not.toBeInTheDocument();
});

test("a published document asks whether it was sent", async () => {
  const { api } = show([step({ progress: { state: "published", draft_id: "dr7", publication_id: "pub1" } })], { [`POST ${P}/events/e1/sent/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "I've sent it" }));
  await userEvent.click(screen.getByRole("button", { name: "Mark as sent" }));
  expect(api.sent(`POST ${P}/events/e1/sent/`)[0]).toMatchObject({ publication_id: "pub1", sent_on: "2026-12-26" });
});

test("Why? gives the clause, the record and the count", async () => {
  show([step()]);
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  const why = screen.getByRole("group", { name: "Why this date" });
  expect(within(why).getByRole("link", { name: "Open Sub-Clause 20.1" })).toHaveAttribute("href", expect.stringContaining("/contract?chunk=k1"));
  expect(within(why).getByRole("link", { name: "Open it" })).toHaveAttribute("href", "/events/e1?item=m1");
  expect(why).toHaveTextContent("4 December (becoming aware) plus 42 calendar days is 15 January 2027.");
});

test("the date can be changed, and put back", async () => {
  const { api } = show([step({ due_date: "2027-01-20", date_changed: true })]);
  await userEvent.click(await screen.findByRole("button", { name: "Change date" }));
  await userEvent.clear(screen.getByLabelText("Due date"));
  await userEvent.type(screen.getByLabelText("Due date"), "2027-01-10");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await userEvent.click(screen.getByRole("button", { name: "Change date" }));
  await userEvent.click(screen.getByRole("button", { name: "Go back to 15 January 2027" }));
  expect(api.sent(`PATCH ${P}/deadlines/d1/`)).toEqual([{ due_date_override: "2027-01-10" }, { due_date_override: null }]);
});

test("Not needed can be undone", async () => {
  const { api } = show([step()], { [`POST ${P}/issues/i1/claim/`]: {}, [`POST ${P}/issues/i1/reopen/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Not needed" }));
  expect(api.sent(`POST ${P}/issues/i1/claim/`)).toEqual([{ wants_claim: false }]);
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/issues/i1/reopen/`)).toHaveLength(1);
  await waitFor(() => expect(api.sent(`POST ${P}/issues/i1/claim/`)[1]).toEqual({ wants_claim: true })); // Straight back to the claim.
});

test("becoming aware is confirmed in one click, or changed", async () => {
  const aware = step({ id: "a", kind: "aware", title: "Did you become aware on 4 December?", due_date: null, deadline_id: null, why: null, aware_on: "2026-12-04" });
  delete aware.decline;
  const { api } = show([aware], { [`POST ${P}/issues/i1/aware/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Yes" }));
  await userEvent.click(screen.getByRole("button", { name: "Change date" }));
  await userEvent.clear(screen.getByLabelText("Became aware on"));
  await userEvent.type(screen.getByLabelText("Became aware on"), "2026-12-03");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/issues/i1/aware/`)).toEqual([{ on_date: "2026-12-04" }, { on_date: "2026-12-03" }]);
});

test("a late reply leads with a follow-up, and still takes their answer", async () => {
  const reply = step({ kind: "outcome", subject: "The Engineer's reply", due_date: "2026-12-20", follow_up_item_id: "s1", chase: { sent_id: "s1", title: "Claim", sent_on: "2026-11-03", remind_on: null, target: null } });
  delete reply.decline;
  const { api } = show([reply], { [`POST ${P}/issues/i1/reject/`]: {} });
  expect(await screen.findByRole("heading", { name: "The Engineer's reply 6 days late" })).toHaveClass("due-text");
  expect(screen.getByRole("link", { name: "Write a follow-up" })).toHaveAttribute("href", "/?item=s1");
  await userEvent.click(screen.getByRole("button", { name: "They've replied" }));
  await userEvent.click(screen.getByRole("button", { name: "They rejected it" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/issues/i1/reject/`)).toEqual([{ on_date: "2026-12-26" }]);
});

test("while the effects continue, the day they end can be recorded", async () => {
  const { api } = show([step({ subject: "Next interim claim", can_end_effects: true })], { [`POST ${P}/events/e1/milestones/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "The effects have ended" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/events/e1/milestones/`)).toEqual([{ kind: "effects_ended", on_date: "2026-12-26" }]);
});

test("a due date you added is done or not needed; one from the AI is also reported", async () => {
  const mine = step({ kind: "due", title: "Send the pumping records", subject: "Send the pumping records", why: { ...step().why!, origin: "ai" } });
  delete mine.decline;
  const { api } = show([mine], { [`POST ${P}/reports/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Not needed" }));
  expect(api.sent(`PATCH ${P}/deadlines/d1/`)).toEqual([{ status: "not_applicable", status_reason: "Not needed" }]);
  expect(api.sent(`POST ${P}/reports/`)).toEqual([{ kind: "due_date_not_applicable", target_id: "d1", comment: "", escalate: false }]);
  await userEvent.click(screen.getByRole("button", { name: "Mark as done" }));
  expect(api.sent(`PATCH ${P}/deadlines/d1/`)[1]).toEqual({ status: "done" });
});

test("three show at once, with the rest behind Show more", async () => {
  show(["1", "2", "3", "4", "5"].map((id) => step({ id, title: `Step ${id}`, due_date: null })));
  expect(await screen.findByRole("heading", { name: "Step 3" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Step 4" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show 2 more" }));
  expect(screen.getByRole("heading", { name: "Step 5" })).toBeInTheDocument();
});

test("a settled event asks to close, and what's settled can be reopened", async () => {
  const close = step({ id: "close", kind: "close", title: "Close this event?", due_date: null, deadline_id: null, why: null });
  delete close.decline;
  const { api, onClose } = show([close], { [`POST ${P}/issues/i1/reopen/`]: {} }, [{ issue_id: "i1", label: "Claim agreed", on: "2026-12-20", kind: "notice" }]);
  await userEvent.click(await screen.findByRole("button", { name: "Yes, close it" }));
  expect(onClose).toHaveBeenCalled();
  expect(screen.getByText(/Claim agreed, 20 December/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Reopen" }));
  expect(api.sent(`POST ${P}/issues/i1/reopen/`)).toHaveLength(1);
});

test("Undo is still offered once the step has left the page", async () => {
  let done = false;
  const { api } = show([], {
    [`GET ${P}/events/e1/next/`]: () => ({ items: done ? [] : [step()], settled: [] }),
    [`POST ${P}/issues/i1/claim/`]: () => { done = true; return {}; },
    [`POST ${P}/issues/i1/reopen/`]: {},
  });
  await userEvent.click(await screen.findByRole("button", { name: "Not needed" }));
  expect(await screen.findByText(NOTHING_NEXT)).toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/issues/i1/reopen/`)).toHaveLength(1);
});

test("what they agreed is kept, in full or with the rest rejected", async () => {
  const reply = step({ kind: "outcome", subject: "The Engineer's reply", due_date: "2027-01-20" });
  delete reply.decline;
  const { api } = show([reply], { [`POST ${P}/issues/i1/settle/`]: {}, [`POST ${P}/issues/i1/reject/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "They've replied" }));
  await userEvent.click(screen.getByRole("button", { name: "They agreed all or part of it" }));
  await userEvent.type(screen.getByLabelText("Extra days"), "6");
  await userEvent.type(screen.getByLabelText("Amount"), "100000");
  await userEvent.click(screen.getByRole("button", { name: "They rejected the rest" }));
  expect(api.sent(`POST ${P}/issues/i1/reject/`)).toEqual([{ on_date: "2026-12-26", agreed_days: "6", agreed_amount: "100000" }]);
});

test("a settled claim says what was won and which statement asked for it, and can be changed", async () => {
  const won = { issue_id: "i9", label: "Claim agreed", on: "2026-12-22", kind: "notice", agreed: { days: 6, amount: 145000, words: "6 days and AED 145,000", asked_for_in: { id: "o1", month: "December" } } };
  const { api } = show([], { [`POST ${P}/issues/i9/agreed/`]: {} }, [won]);
  expect(await screen.findByText(/Claim agreed, 22 December: 6 days and AED 145,000/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Asked for in December's IPA" })).toHaveAttribute("href", "/payments?payment=o1");
  await userEvent.click(screen.getByRole("button", { name: "Change" }));
  await userEvent.clear(screen.getByLabelText("Extra days"));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/issues/i9/agreed/`)).toEqual([{ agreed_days: null, agreed_amount: "145000" }]);
});

test("an event that reads like a payment can move to its month, or stay", async () => {
  const ask = step({ id: "payment", kind: "is_payment", title: "Is this a payment, not an event?", due_date: null, deadline_id: null, why: null, payment_id: "o1", choices: [{ id: "n1", month: "November 2026" }, { id: "o1", month: "October 2026" }] });
  const { api } = show([ask], { [`POST ${P}/events/e1/move-to-payment/`]: { payment_id: "o1" } });
  expect(await screen.findByLabelText("Which month?")).toHaveValue("o1");
  await userEvent.click(screen.getByRole("button", { name: "No, it's an event" }));
  await userEvent.click(screen.getByRole("button", { name: "Move it to Payments" }));
  expect(api.sent(`POST ${P}/events/e1/move-to-payment/`)).toEqual([{ stays_event: true }, { payment_id: "o1" }]);
});

test("when the AI didn't answer, the event says so and can try again", async () => {
  const { api } = show([step({ kind: "ai_failed", title: "The AI couldn't read this event's emails", due_date: null })], { [`POST ${P}/events/e1/read-again/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(api.sent(`POST ${P}/events/e1/read-again/`)).toHaveLength(1);
  expect(await screen.findByText(/Reading them again/)).toBeInTheDocument();
});
