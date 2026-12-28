import { within, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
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
  sources: [{ item_id: "i1", title: "TC-1 gearbox failed", date: "2026-12-09", quote: "slewing gearbox failed", link: "/events/e1?item=i1" }],
  clause: { chunk_id: "c1", label: "General Conditions, 20.1", quote: "not later than 28 days" }, changes: [],
  edits: [{ key: "aware_on", label: "When you became aware", kind: "date", value: null, ai_value: "2026-12-09" }],
  edited: false, due_date: null, can_remind: true, remind_at: null,
  dismiss_reasons: [{ id: "already_done", label: "Already done" }, { id: "doesnt_affect_us", label: "Doesn't affect us" }],
  ...overrides,
});

test("Why? shows the exact clause", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card()} />);
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  const why = screen.getByRole("group", { name: "Why Threadline suggests this" });
  expect(why).toHaveTextContent("“not later than 28 days”");
});

test("a request for more opens the email it came from, ready to answer", async () => {
  stubApi({ [`POST ${P}/suggestions/s1/accept/`]: { event_id: "e1", link: "/?item=i1" } });
  const Where = () => <p>At {useLocation().pathname}{useLocation().search}</p>;
  renderInProject(
    <Routes><Route path="/events/e1" element={<SuggestionCard card={card({ type: "details_asked", title: "They asked for more on your claim", action: "Write a reply", edits: [] })} />} /><Route path="*" element={<Where />} /></Routes>,
    "/events/e1",
  );
  await userEvent.click(await screen.findByRole("button", { name: "Write a reply" }));
  expect(await screen.findByText("At /?item=i1")).toBeInTheDocument();
});

test("a question is turned down with No", () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ type: "in_writing", title: "Is this instruction in writing now?", action: "Yes, it is" })} />);
  expect(screen.getByRole("button", { name: "No" })).toBeInTheDocument();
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

test("a card that can't wait offers no Remind me later", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ type: "statement_sent", can_remind: false })} />);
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

test("the email it's about is in view, linked to where it's filed, with its words", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ clause: null })} />);
  expect(await screen.findByRole("link", { name: "TC-1 gearbox failed" })).toHaveAttribute("href", "/events/e1?item=i1");
  expect(screen.getByText("slewing gearbox failed")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Why?" })); // Always there, and always with a link.
  expect(within(screen.getByRole("group", { name: "Why Threadline suggests this" })).getByRole("link", { name: "TC-1 gearbox failed" })).toBeInTheDocument();
});

test("other emails behind a card are under Why?", async () => {
  stubApi({});
  const second = { item_id: "i2", title: "TC-1 still down", date: "2026-12-12", quote: "still out of service", link: "/?item=i2" };
  renderInProject(<SuggestionCard card={card({ sources: [...card().sources, second] })} />);
  expect(screen.queryByRole("link", { name: "TC-1 still down" })).not.toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  expect(screen.getByRole("link", { name: "TC-1 still down" })).toHaveAttribute("href", "/?item=i2");
});

test("a notice says who caused it and which clause may entitle you", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ cause: "The Employer", entitlement: { chunk_id: "c2", label: "General Conditions, 2.1", quote: "entitles the Contractor" } })} />);
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  const why = screen.getByRole("group", { name: "Why Threadline suggests this" });
  expect(why).toHaveTextContent("Who caused it: The EmployerWhat may entitle you: General Conditions, 2.1“entitles the Contractor”The time for giving notice: General Conditions, 20.1");
  expect(screen.getByRole("link", { name: "General Conditions, 2.1" })).toHaveAttribute("href", "/contract?chunk=c2&quote=entitles%20the%20Contractor");
});

test("what looks wrong about its email is said on the card", async () => {
  stubApi({});
  renderInProject(<SuggestionCard card={card({ checks: ["This email is from sam@northgate.example. Nobody there has written on this project before."] })} />);
  expect(await screen.findByText(/Nobody there has written on this project before/)).toHaveTextContent(/^Check first:/);
});
