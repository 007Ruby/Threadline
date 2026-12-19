import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item, TimelineEntry } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const item = (extra: Partial<Item> = {}): Item => ({
  id: "a", type: "email", title: "Pumping logs", body: "Logs attached.", occurred_on: "2026-12-10", added_at: "", event_id: null,
  event_title: null, tab: "action", email: null, suggestion: null, ...extra,
});
const entry = (extra: Partial<TimelineEntry>): TimelineEntry => ({
  id: "i1", kind: "email", date: "2026-12-10", title: "Pumping logs", body: "Logs attached.", responds_to_id: null, status: null,
  direction: "received", also_in: [], owner: "Noor Khalil", mine: true, private: true, ...extra,
});
const EVENT = (timeline: TimelineEntry[]) => ({
  id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", binned_at: null, timeline,
});

afterEach(() => vi.unstubAllGlobals());

const reader = () => screen.getByRole("region", { name: "Open item" });

test("filing shares by default, and Keep private files it for you alone", async () => {
  const api = stubApi({
    [`GET ${P}/items/`]: [item()],
    [`GET ${P}/events/`]: [{ id: "e1", title: "Groundwater" }],
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 },
    [`POST ${P}/items/a/link/`]: {},
  });
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Logs attached.");
  const box = within(reader()).getByRole("checkbox", { name: /Keep private/ });
  expect(box).not.toBeChecked();
  await userEvent.click(within(reader()).getByRole("checkbox", { name: "Groundwater" }));
  await userEvent.click(box);
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1"], private: true }]);
  expect(await screen.findByText("Filed under Groundwater, kept private.")).toBeInTheDocument();
});

test("an already-filed item can be made private without changing its events", async () => {
  const api = stubApi({
    [`GET ${P}/items/`]: [item({ tab: "filed", event_id: "e1", event_title: "Groundwater", events: [{ id: "e1", title: "Groundwater" }] })],
    [`GET ${P}/events/`]: [{ id: "e1", title: "Groundwater" }],
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 0, due_soon: 0 },
    [`POST ${P}/items/a/link/`]: {},
  });
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Logs attached.");
  const file = within(reader()).getByRole("button", { name: "File" });
  expect(file).toBeDisabled();
  await userEvent.click(within(reader()).getByRole("checkbox", { name: /Keep private/ }));
  await userEvent.click(file);
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1"], private: true }]);
});

function renderEvent() {
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
}

test("your private record carries a lock and can be shared", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT([entry({})]), [`POST ${P}/items/i1/privacy/`]: {} });
  renderEvent();
  expect(await screen.findByText("🔒 Only you")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Pumping logs/ }));
  expect(screen.getByText("Only you can see this record. Colleagues see no sign of it.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Share with the project" }));
  expect(api.sent(`POST ${P}/items/i1/privacy/`)).toEqual([{ private: false }]);
});

test("a colleague's shared record shows who filed it and can't be changed", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT([entry({ mine: false, private: false })]) });
  renderEvent();
  await userEvent.click(await screen.findByRole("button", { name: /Pumping logs/ }));
  expect(screen.getByText("Filed by Noor Khalil")).toBeInTheDocument();
  expect(screen.queryByText("🔒 Only you")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Make private|Share with the project/ })).not.toBeInTheDocument();
});

test("a fact from your private record can't be confirmed until the record is shared", async () => {
  stubApi({
    [`GET ${P}/events/e1/`]: {
      ...EVENT([]),
      facts: [{ id: "f1", kind: "cost", label: "Discounted rate", value: "AED 1,950", quote: "AED 1,950", status: "suggested",
        item_id: "i1", item_title: "Pumping logs", date: null, number: "1950", currency: "AED", private: true }],
    },
  });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  expect(within(sheet).getByText("🔒 Only you")).toBeInTheDocument();
  expect(within(sheet).queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
  expect(within(sheet).getByText(/Share the record to confirm this/)).toBeInTheDocument();
});
