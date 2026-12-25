import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { DueDateSource } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { CalendarPage } from "./CalendarPage";
import { EventDetailPage } from "./EventDetailPage";
import { EventsPage } from "./EventsPage";

const P = "/api/projects/p1";
const SUGGESTION: DueDateSource = {
  id: "s1", action: "Give notice of claim", due_date: "2026-12-01", start_date: "2026-11-03", period_days: 28,
  day_basis: "calendar", origin: "suggested", reason: "The delay started it.",
  clause: { chunk_id: "k2", label: "Part I, 20.1", quote: "not later than 28 days" },
  start_record: { item_id: "m1", event_id: "e1", title: "Site note", date: "2026-11-01" },
};
const DETAIL = {
  id: "e1", title: "Drawings delay", description: "", occurred_on: null, status: "open",
  suggested_due_dates: [SUGGESTION],
  timeline: [
    { id: "d1", kind: "deadline", date: "2026-12-01", title: "Give notice", body: "", responds_to_id: null, status: "open" },
    { id: "d2", kind: "deadline", date: "2026-11-20", title: "Old step", body: "", responds_to_id: null, status: "done" },
    { id: "m1", kind: "manual", date: "2026-11-01", title: "Site note", body: "Original note", responds_to_id: null, status: null },
  ],
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function renderEvent(routes: Record<string, unknown>, route = "/events/e1") {
  const api = stubApi({ [`GET ${P}/events/e1/`]: DETAIL, ...routes });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, route);
  return api;
}
test("only open due dates get a Why? button", async () => {
  renderEvent({});
  await screen.findByText("Due: Give notice");
  expect(screen.getAllByRole("button", { name: "Why is this due?" })).toHaveLength(1);
});
test("a manual due date can name the record that starts it", async () => {
  const api = renderEvent({ [`POST ${P}/events/e1/deadlines/`]: {} });
  await userEvent.type(await screen.findByLabelText("Due action"), "Reply to RFI");
  await userEvent.selectOptions(screen.getByLabelText("Started by record (optional)"), "Site note");
  expect(screen.getByLabelText("Counted from")).toHaveValue("2026-11-01");
  await userEvent.type(screen.getByLabelText("Calendar days"), "7");
  await userEvent.click(screen.getByRole("button", { name: "Add due date" }));
  expect(api.sent(`POST ${P}/events/e1/deadlines/`)).toEqual([
    { action: "Reply to RFI", start_date: "2026-11-01", period_days: 7, source_item_id: "m1" },
  ]);
});

test("the events list offers a Why? beside the next due date", async () => {
  stubApi({
    [`GET ${P}/events/`]: [
      { id: "e1", title: "Drawings delay", description: "", occurred_on: null, status: "open", item_count: 1, last_activity: null, next_due: "2026-12-01", next_due_id: "d1" },
      { id: "e2", title: "Quiet", description: "", occurred_on: null, status: "open", item_count: 0, last_activity: null, next_due: null, next_due_id: null },
    ],
  });
  renderInProject(<Routes><Route path="/events" element={<EventsPage />} /></Routes>, "/events");
  await screen.findByText("Quiet");
  expect(screen.getAllByRole("button", { name: "Why is this due?" })).toHaveLength(1);
});

test("the calendar offers a Why? beside due dates only", async () => {
  vi.useFakeTimers({ now: new Date(2026, 10, 4), toFake: ["Date"] });
  stubApi({
    [`GET ${P}/calendar/?month=2026-11`]: {
      "2026-11-04": { entries: [{ id: "d1", kind: "due", label: "Due: Notice", event_id: "e1" }, { id: "a1", kind: "action", label: "Letter", event_id: "e1" }], items: [] },
    },
  });
  renderInProject(<CalendarPage />, "/calendar");
  await screen.findByRole("link", { name: "Due: Notice" });
  await userEvent.click(screen.getByRole("button", { name: "Open 04 Nov 2026" }));
  const panel = screen.getByRole("region", { name: "Activity on 04 Nov 2026" });
  expect(within(panel).getAllByRole("button", { name: "Why is this due?" })).toHaveLength(1);
});
