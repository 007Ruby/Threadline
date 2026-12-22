import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { sampleDraft } from "../test/drafts";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { DraftPage } from "./drafting/DraftPage";
import { EventDetailPage } from "./EventDetailPage";
import { InboxPage } from "./InboxPage";

afterEach(() => vi.unstubAllGlobals());

const P = "/api/projects/p1";
const email = (extra: Partial<Item> = {}): Item => ({
  id: "a", type: "email", title: "Re: TC-1 notice", body: "Please send the crane hire agreement.", occurred_on: "2026-12-16", added_at: "",
  event_id: null, event_title: null, tab: "action", suggestion: null, not_relevant: false, mine: true, suspicious_reason: "",
  email: { direction: "received", from: "Engineer <eng@engineer.example>", to: ["ruby@buildco.example"], cc: [], attachments: [] },
  ...extra,
});
const response = sampleDraft({
  id: "r1", kind: "response", title: "Re: TC-1 notice",
  item: { id: "a", title: "Re: TC-1 notice", private: false, events: [] },
  follow_up_suggested: true,
});
delete response.event;  // A response belongs to its email, not an event.

function inbox(item: Item, responses: unknown[] = []) {
  const api = stubApi({
    [`GET ${P}/items/`]: [item], [`GET ${P}/events/`]: [], [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 0, due_soon: 0 },
    [`GET ${P}/items/a/responses/`]: responses,
    [`POST ${P}/items/a/responses/`]: response,
  });
  renderInProject(<Routes><Route path="/" element={<InboxPage />} /><Route path="/drafts/:draftId" element={<p>Draft page</p>} /></Routes>, "/?item=a");
  return api;
}

test("Draft response starts a response to your email and opens it", async () => {
  const api = inbox(email());
  await userEvent.click(await screen.findByRole("button", { name: "Draft response" }));
  expect(api.sent(`POST ${P}/items/a/responses/`)).toHaveLength(1);
  expect(await screen.findByText("Draft page")).toBeInTheDocument();
});

test("emails you sent can be followed up, and earlier responses are listed", async () => {
  inbox(email({ email: { ...email().email!, direction: "sent" } }), [{ id: "r1", kind: "response", title: "Chasing the hire agreement", status: "ready", created_at: "2026-12-17T08:00:00Z", follow_up: true, item_id: "a" }]);
  expect(await screen.findByRole("button", { name: "Draft response" })).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: "Chasing the hire agreement" })).toHaveAttribute("href", "/drafts/r1");
});

test("phishing emails and colleagues' emails get no Draft response", async () => {
  inbox(email({ suspicious_reason: "The sender's address doesn't match its name." }));
  await screen.findByText("Please send the crane hire agreement.");
  expect(screen.queryByRole("button", { name: "Draft response" })).not.toBeInTheDocument();
});

test("a response can be marked as a follow-up, as the AI suggests, and shows its note", async () => {
  let draft = { ...response, version: { ...response.version!, note: "This response would be more accurate if the email was filed." } };
  const api = stubApi({
    [`GET ${P}/drafts/r1/`]: () => draft,
    [`PATCH ${P}/drafts/r1/`]: (body: { follow_up: boolean }) => (draft = { ...draft, follow_up: body.follow_up }),
  });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/r1");
  expect(await screen.findByRole("note")).toHaveTextContent("more accurate if the email was filed");
  expect(screen.getByText(/The AI suggests ticking this/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Re: TC-1 notice" })).toHaveAttribute("href", "/?item=a");
  // Unfiled: uploads stay with the email, so there's nothing to keep private.
  expect(screen.queryByLabelText("Keep private")).not.toBeInTheDocument();
  expect(screen.getByText("Uploads stay with this email, visible only to you.")).toBeInTheDocument();
  await userEvent.click(screen.getByLabelText("Mark as follow-up"));
  expect(api.sent(`PATCH ${P}/drafts/r1/`)).toEqual([{ follow_up: true }]);
  expect(await screen.findByLabelText("Mark as follow-up")).toBeChecked();
});

test("your own email on an event opens in the Inbox, where it can be answered", async () => {
  stubApi({
    [`GET ${P}/events/e1/`]: {
      id: "e1", title: "Crane breakdown", description: "", occurred_on: null, status: "open", binned_at: null,
      timeline: [
        { id: "a", kind: "email", date: "2026-12-16", title: "Re: TC-1 notice", body: "", responds_to_id: null, status: null, direction: "received", also_in: [], mine: true },
        { id: "b", kind: "email", date: "2026-12-15", title: "Noor's email", body: "", responds_to_id: null, status: null, direction: "received", also_in: [], mine: false },
      ],
    },
    [`GET ${P}/events/e1/drafts/`]: [],
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: /Re: TC-1 notice/ }));
  expect(screen.getByRole("link", { name: "Open in Inbox" })).toHaveAttribute("href", "/?item=a");
  await userEvent.click(screen.getByRole("button", { name: /Noor's email/ }));
  expect(screen.getAllByRole("link", { name: "Open in Inbox" })).toHaveLength(1);
});
