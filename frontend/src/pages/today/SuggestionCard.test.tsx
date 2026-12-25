import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { SuggestionCard as Card } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { SuggestionCard } from "./SuggestionCard";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const card = (overrides: Partial<Card> = {}): Card => ({
  id: "s1", type: "notice_needed", title: "Give notice", action: "Start the notice", small: false,
  reason: "The breakdown delays lifting.", new_evidence: "", event: { id: "e1", title: "Crane breakdown" }, issue_id: null,
  sources: [{ item_id: "i1", title: "TC-1 gearbox failed", date: "2026-12-09", quote: "slewing gearbox failed" }],
  clause: { chunk_id: "c1", label: "General Conditions, 20.1", quote: "not later than 28 days" }, changes: [],
  edits: [{ key: "aware_on", label: "When you became aware", kind: "date", value: null, ai_value: "2026-12-09" }],
  edited: false, due_date: null, can_remind: true, remind_at: null,
  dismiss_reasons: [{ id: "already_done", label: "Already done" }, { id: "doesnt_affect_us", label: "Doesn't affect us" }],
  ...overrides,
});

test("Why? shows the exact clause and the email", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card()} />);
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  const why = screen.getByRole("group", { name: "Why Threadline suggests this" });
  expect(why).toHaveTextContent("“not later than 28 days”");
  expect(screen.getByRole("link", { name: "TC-1 gearbox failed" })).toHaveAttribute("href", "/?item=i1");
});

test("Change date offers only a date picker, and is saved as chosen", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/edit/`]: { card: card() } });
  renderInProject(<SuggestionCard card={card()} />);
  await userEvent.click(await screen.findByRole("button", { name: "Change date" }));
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("When you became aware"));
  await userEvent.type(screen.getByLabelText("When you became aware"), "2026-12-10");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/suggestions/s1/edit/`)).toEqual([{ values: { aware_on: "2026-12-10" } }]);
});

test("an edited card shows the AI's value beside yours, with undo", async () => {
  const edited = card({ edits: [{ key: "aware_on", label: "When you became aware", kind: "date", value: "2026-12-10", ai_value: "2026-12-09" }], edited: true });
  stubApi({});
  renderInProject(<SuggestionCard card={edited} />);
  expect(await screen.findByText(/Threadline suggested 09 Dec 2026, you chose 10 Dec 2026/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
});

test("Not needed asks why, and Already done asks for the date", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/dismiss/`]: { card: card() } });
  renderInProject(<SuggestionCard card={card()} />);
  await userEvent.click(await screen.findByRole("button", { name: "Not needed" }));
  await userEvent.click(screen.getByRole("button", { name: "Already done" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/suggestions/s1/dismiss/`)[0]).toMatchObject({ reason: "already_done" });
});

test("an out-of-date card shows the difference with a tick each", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: { card: card() } });
  renderInProject(<SuggestionCard card={card({ type: "out_of_date", title: "Threadline is out of date", action: "Update", edits: [],
    changes: [{ field: "effects_ended_on", label: "Effects ended", current: "ongoing", proposed: "2027-03-03" }] })} />);
  expect(await screen.findByText("Effects ended: Threadline says ongoing → Email says 03 Mar 2027")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Update" }));
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ ticked: ["effects_ended_on"] }]);
});

test("a contract deadline card offers no Remind me later", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ type: "statement_due", can_remind: false })} />);
  await screen.findByText("Give notice");
  expect(screen.queryByRole("button", { name: "Remind me later" })).not.toBeInTheDocument();
});

test("a question about an email you sent is answered Yes or No", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: { event_id: "e1" } });
  renderInProject(<SuggestionCard here card={card({ type: "mark_sent", document: "notice", title: "Is this your notice?", action: "Yes, mark it as sent" })} />);
  expect(screen.getByRole("button", { name: "No" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Crane breakdown" })).not.toBeInTheDocument(); // It's already on that event.
  await userEvent.click(screen.getByRole("button", { name: "Yes, mark it as sent" }));
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toHaveLength(1);
});

test("Start the notice opens the draft straight away", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: { event_id: "e1" }, [`POST ${P}/events/e1/drafts/`]: { id: "d9" } });
  renderInProject(<Routes><Route path="/" element={<SuggestionCard card={card()} />} /><Route path="/drafts/d9" element={<p>Draft page</p>} /></Routes>);
  await userEvent.click(screen.getByRole("button", { name: "Start the notice" }));
  expect(await screen.findByText("Draft page")).toBeInTheDocument();
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "notice" }]);
});
