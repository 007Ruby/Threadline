import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { HOLD_TIMERS, hold } from "../test/hold";
import { PROJECT, renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { BinPage } from "./BinPage";
import { EventDetailPage } from "./EventDetailPage";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const MEMBER = { ...PROJECT, my_role: "member" as const, can_manage: false };
const EVENT = { id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", timeline: [], binned_at: null };
const item = (id: string, extra: Partial<Item> = {}): Item => ({
  id, type: "manual", title: `Record ${id}`, body: `Body ${id}`, occurred_on: "2026-12-10", added_at: "", event_id: null, event_title: null,
  tab: "action", email: null, suggestion: null, ...extra,
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function renderEvent(project = PROJECT) {
  renderInProject(
    <Routes>
      <Route path="/events" element={<p>Events list</p>} />
      <Route path="/events/:eventId" element={<EventDetailPage />} />
    </Routes>,
    "/events/e1",
    project,
  );
}

async function holdDown(name: string) {
  const button = await screen.findByRole("button", { name });
  vi.useFakeTimers(HOLD_TIMERS);
  hold(button);
  vi.useRealTimers();
}

test("a manager holds Move to Bin to bin an event, and can undo it", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT, [`DELETE ${P}/events/e1/`]: undefined, [`POST ${P}/events/e1/restore/`]: {} });
  renderEvent();
  await holdDown("Hold to move this event to the Bin");
  expect(await screen.findByText("Events list")).toBeInTheDocument();
  expect(api.sent(`DELETE ${P}/events/e1/`)).toHaveLength(1);
  expect(screen.getByRole("status")).toHaveTextContent("Moved “Groundwater” to the Bin.");
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/events/e1/restore/`)).toHaveLength(1);
});

test("members who aren't managers don't get Move to Bin", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT });
  renderEvent(MEMBER);
  expect(await screen.findByRole("heading", { name: "Groundwater" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Bin/ })).not.toBeInTheDocument();
});

test("a binned event opens read-only, with a way to restore it", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: { ...EVENT, binned_at: "2026-12-17T09:00:00Z" }, [`POST ${P}/events/e1/restore/`]: {} });
  renderEvent();
  const banner = await screen.findByRole("note");
  expect(banner).toHaveTextContent("This event is in the Bin");
  expect(within(screen.getByRole("navigation", { name: "Breadcrumb" })).getByRole("link", { name: "Bin" })).toHaveAttribute("href", "/bin");
  expect(screen.queryByRole("button", { name: "Close event" })).not.toBeInTheDocument();
  expect(screen.queryByText("Record an action")).not.toBeInTheDocument();
  await userEvent.click(within(banner).getByRole("button", { name: "Restore" }));
  expect(api.sent(`POST ${P}/events/e1/restore/`)).toHaveLength(1);
});

test("an unfiled inbox item can be held into the Bin, a filed one can't", async () => {
  const api = stubApi({
    [`GET ${P}/items/`]: [item("a"), item("b", { tab: "filed", event_id: "e1", event_title: "Groundwater" })],
    [`GET ${P}/events/`]: [{ id: "e1", title: "Groundwater" }],
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 },
    [`DELETE ${P}/items/a/`]: undefined,
    [`POST ${P}/items/a/restore/`]: {},
  });
  renderInProject(<InboxPage />, "/?item=a");
  await holdDown("Hold to move this item to the Bin");
  expect(await screen.findByText("Moved “Record a” to the Bin.")).toBeInTheDocument();
  expect(api.sent(`DELETE ${P}/items/a/`)).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/items/a/restore/`)).toHaveLength(1);
  await userEvent.click(screen.getByRole("tab", { name: /Filed/ }));
  await userEvent.click(screen.getByRole("button", { name: /Record b/ }));
  expect(screen.queryByRole("button", { name: "Hold to move this item to the Bin" })).not.toBeInTheDocument();
});

const BIN = {
  can_restore: true,
  events: [{ id: "e1", title: "Groundwater", binned_at: "2026-12-17T09:00:00Z", binned_by: "Ruby", item_count: 3 }],
  items: [{ id: "i1", title: "Parking pass", binned_at: "2026-12-16T09:00:00Z", binned_by: "Ruby", kind: "email", occurred_on: "2026-12-05" }],
};

test("the Bin lists events and records, and restores them", async () => {
  const api = stubApi({ [`GET ${P}/bin/`]: BIN, [`POST ${P}/events/e1/restore/`]: {}, [`POST ${P}/items/i1/restore/`]: {} });
  renderInProject(<BinPage />, "/bin");
  const events = await screen.findByRole("region", { name: "Binned events" });
  expect(within(events).getByRole("link", { name: "Groundwater" })).toHaveAttribute("href", "/events/e1");
  expect(within(events).getByText(/3 records · Moved here 17 Dec 2026 by Ruby/)).toBeInTheDocument();
  await userEvent.click(within(events).getByRole("button", { name: "Restore" }));
  const records = screen.getByRole("region", { name: "Binned records" });
  expect(within(records).getByText(/Email from 05 Dec 2026/)).toBeInTheDocument();
  await userEvent.click(within(records).getByRole("button", { name: "Restore" }));
  expect(api.sent(`POST ${P}/events/e1/restore/`)).toHaveLength(1);
  expect(api.sent(`POST ${P}/items/i1/restore/`)).toHaveLength(1);
});

test("members restore their own records but not events", async () => {
  stubApi({ [`GET ${P}/bin/`]: { ...BIN, can_restore: false } });
  renderInProject(<BinPage />, "/bin", MEMBER);
  expect(await screen.findByText("Only project managers can restore events from the Bin.")).toBeInTheDocument();
  const events = screen.getByRole("region", { name: "Binned events" });
  expect(within(events).queryByRole("button", { name: "Restore" })).not.toBeInTheDocument();
  const records = screen.getByRole("region", { name: "Binned records" });
  expect(within(records).getByRole("button", { name: "Restore" })).toBeInTheDocument();
});

test("an empty Bin says so", async () => {
  stubApi({ [`GET ${P}/bin/`]: { can_restore: true, events: [], items: [] } });
  renderInProject(<BinPage />, "/bin");
  expect(await screen.findByText("The Bin is empty.")).toBeInTheDocument();
});
