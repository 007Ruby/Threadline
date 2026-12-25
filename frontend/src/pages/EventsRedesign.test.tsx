import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { EventsPage } from "./EventsPage";

const P = "/api/projects/p1";
const card = (id: string, title: string, next_due: string | null, extra = {}) => ({
  id, title, description: "", occurred_on: null, status: "open", item_count: 1, last_activity: "2026-12-01T12:00:00Z", next_due, ...extra,
});
const DETAIL = {
  id: "e1", title: "Groundwater", description: "Water at -4.2 m.", occurred_on: null, status: "open",
  timeline: [
    { id: "m1", kind: "email", date: "2026-12-10", title: "Minutes 18", body: "", responds_to_id: null, status: null, direction: "received", party: "Layla Nasser <l.nasser@engineer.example>", also_in: [{ id: "e2", title: "EI-044" }] },
    { id: "s1", kind: "email", date: "2026-11-20", title: "Our notice", body: "", responds_to_id: null, status: null, direction: "sent", also_in: [] },
    { id: "a1", kind: "action", date: "2026-11-19", title: "Pumps mobilised", body: "", responds_to_id: null, status: null, also_in: [] },
  ],
};

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 10, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function renderAt(route: string) {
  renderInProject(
    <Routes>
      <Route path="/events" element={<EventsPage />} />
      <Route path="/events/:eventId" element={<EventDetailPage />} />
    </Routes>,
    route,
  );
}

test("cards say how long is left, coloured by how soon", async () => {
  stubApi({
    [`GET ${P}/events/`]: [
      card("e1", "Payment", "2026-12-15"), card("e2", "Claim", "2026-12-22"), card("e3", "Variation", "2027-02-01"),
      card("e4", "Late notice", "2026-12-07"), card("e5", "No dates", null), card("e6", "Old", null, { status: "closed" }),
    ],
  });
  renderAt("/events");
  expect(await screen.findByText("5 open · 3 with a due date in the next 14 days")).toBeInTheDocument();
  const line = (title: string) => within(screen.getByRole("link", { name: new RegExp(title) })).getByText(/Next due/);
  expect(line("Payment")).toHaveTextContent("Next due 15 Dec 2026 · in 5 days");
  expect(line("Payment")).toHaveClass("next-due-due");
  expect(line("Claim")).toHaveClass("next-due-soon");
  expect(line("Variation")).toHaveClass("next-due-later");
  expect(line("Late notice")).toHaveTextContent("3 days late");
  expect(screen.getByRole("link", { name: /Old/ })).toHaveClass("event-card-closed");
});

test("sorting is one tap on a segmented control", async () => {
  stubApi({ [`GET ${P}/events/`]: [card("e1", "Later", "2027-01-30"), card("e2", "Sooner", "2026-12-20", { last_activity: "2026-11-01T00:00:00Z" })] });
  renderAt("/events");
  await screen.findByRole("link", { name: /Later/ });
  const sort = screen.getByRole("group", { name: "Sort by" });
  await userEvent.click(within(sort).getByRole("button", { name: "Next due date" }));
  expect(within(sort).getByRole("button", { name: "Next due date" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Sooner", "Later"]);
});

test("Close event and Move to Bin sit at the top, across from the way back", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  const top = (await screen.findByRole("link", { name: "All events" })).parentElement!;
  expect(within(top).getByRole("button", { name: "Close event" })).toBeInTheDocument();
  expect(within(top).getByRole("button", { name: "Hold to move this event to the Bin" })).toBeInTheDocument();
});

test("What's happened says what each record is and who it's with, and nothing about what's due", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  const trail = await screen.findByRole("region", { name: "What's happened" });
  expect(within(trail).getByRole("button", { name: /10 December · Received from Layla Nasser Minutes 18/ })).toBeInTheDocument();
  expect(within(trail).getByRole("button", { name: /20 November · Sent Our notice/ })).toBeInTheDocument();
  expect(within(trail).getByRole("button", { name: /19 November · Note Pumps mobilised/ })).toBeInTheDocument();
  expect(within(trail).queryByText(/due/i)).not.toBeInTheDocument();
});

test("there is no issues tracker, status bar or record picker", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  await screen.findByRole("region", { name: "What's happened" });
  expect(screen.queryByRole("region", { name: "Issues" })).not.toBeInTheDocument();
  for (const gone of [/must be included/, "Open due dates", "Records"]) expect(screen.queryByText(gone)).not.toBeInTheDocument();
});

test("a record filed under other events links to them", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  const other = await screen.findByRole("link", { name: "EI-044" });
  expect(other).toHaveAttribute("href", "/events/e2?item=m1");
  expect(other.closest("li")).toHaveAttribute("id", "item-m1");
});

test("one Add button offers everything, one form at a time", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: "Add" }));
  const choices = screen.getByRole("group", { name: "What do you want to add?" });
  expect(within(choices).getAllByRole("button").map((button) => button.textContent)).toEqual(["A note or file", "Something you sent", "A milestone", "A due date"]);
  await userEvent.click(within(choices).getByRole("button", { name: "A milestone" }));
  expect(screen.getByRole("form", { name: "Add a milestone" })).toBeInTheDocument();
  await userEvent.click(within(choices).getByRole("button", { name: "A due date" }));
  expect(screen.queryByRole("form", { name: "Add a milestone" })).not.toBeInTheDocument();
});
