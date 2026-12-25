import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { EventsPage } from "./EventsPage";

const P = "/api/projects/p1";
const SUMMARY = [
  { id: "e1", title: "Drawings delay", description: "", occurred_on: null, status: "open", item_count: 2, last_activity: "2026-11-01T12:00:00Z", next_due: "2026-12-01" },
  { id: "e2", title: "Façade change", description: "", occurred_on: null, status: "open", item_count: 0, last_activity: null, next_due: null },
];
const DETAIL = {
  id: "e1", title: "Drawings delay", description: "Late drawings", occurred_on: null, status: "open",
  timeline: [
    { id: "a1", kind: "action", date: "2026-11-03", title: "Notice sent", body: "Reference 142", responds_to_id: "m1", status: null },
    { id: "m1", kind: "manual", date: "2026-11-01", title: "Site note", body: "Original note", responds_to_id: null, status: null },
  ],
};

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

test("cards show the server's summary", async () => {
  stubApi({ [`GET ${P}/events/`]: SUMMARY });
  renderAt("/events");
  const card = await screen.findByRole("link", { name: /Drawings delay/ });
  expect(within(card).getByText(/2 items/)).toBeInTheDocument();
  expect(within(card).getByText(/Next due 01 Dec 2026/)).toBeInTheDocument();
});

test("search filters events", async () => {
  stubApi({ [`GET ${P}/events/`]: SUMMARY });
  renderAt("/events");
  await userEvent.click(await screen.findByRole("button", { name: "Search events" }));
  await userEvent.type(screen.getByRole("searchbox", { name: "Search events" }), "façade");
  expect(screen.queryByRole("link", { name: /Drawings/ })).not.toBeInTheDocument();
});

test("creating an event opens it", async () => {
  const api = stubApi({
    [`GET ${P}/events/`]: [],
    [`POST ${P}/events/`]: { id: "e1" },
    [`GET ${P}/events/e1/`]: { ...DETAIL, timeline: [] },
  });
  renderAt("/events");
  await userEvent.click(await screen.findByRole("button", { name: "New event" }));
  await userEvent.type(screen.getByLabelText("New event title"), "Crane");
  await userEvent.click(screen.getByRole("button", { name: "Create event" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([{ title: "Crane" }]);
  expect(await screen.findByText(/Nothing yet\. File an email here/)).toBeInTheDocument();
});

test("items expand, and response links reveal the original", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: /Notice sent/ }));
  expect(screen.getByText("Reference 142")).toBeInTheDocument();
  await userEvent.click(within(screen.getByText(/Written in response to/)).getByRole("button", { name: "Site note" }));
  expect(screen.getByText("Original note")).toBeInTheDocument();
});

test("a deep link expands the item and removes its highlight after two seconds", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: DETAIL });
  renderAt("/events/e1?item=a1");
  expect(await screen.findByText("Reference 142")).toBeInTheDocument();
  const item = document.getElementById("item-a1");
  expect(item).toHaveClass("highlighted");
  await act(() => new Promise((resolve) => setTimeout(resolve, 2100)));
  expect(item).not.toHaveClass("highlighted");
});

test("a note goes with its date and files, then the form closes", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: DETAIL, [`POST ${P}/events/e1/actions/`]: {} });
  renderAt("/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: "Add" }));
  await userEvent.click(screen.getByRole("button", { name: "A note or file" }));
  await userEvent.type(screen.getByLabelText("What happened"), "Pumps arrived");
  await userEvent.upload(screen.getByLabelText("Files (optional)"), new File(["2 pumps"], "delivery.txt"));
  await userEvent.click(screen.getByRole("button", { name: "Add note" }));
  const form = api.sent(`POST ${P}/events/e1/actions/`)[0] as FormData;
  expect(form.get("title")).toBe("Pumps arrived");
  expect((form.get("file") as File).name).toBe("delivery.txt");
  expect(screen.queryByLabelText("What happened")).not.toBeInTheDocument();
});

test("a due date sends its period and not a calculated date", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: DETAIL, [`POST ${P}/events/e1/deadlines/`]: {} });
  renderAt("/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: "Add" }));
  await userEvent.click(screen.getByRole("button", { name: "A due date" }));
  await userEvent.type(screen.getByLabelText("What's due"), "Notice");
  await userEvent.type(screen.getByLabelText("Days"), "28");
  await userEvent.click(screen.getByRole("button", { name: "Add due date" }));
  const sent = api.sent(`POST ${P}/events/e1/deadlines/`)[0];
  expect(sent).toMatchObject({ action: "Notice", period_days: 28 });
  expect(sent).not.toHaveProperty("due_date");
});

test("an event can be closed", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: DETAIL, [`PATCH ${P}/events/e1/`]: {} });
  renderAt("/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: "Close event" }));
  expect(api.sent(`PATCH ${P}/events/e1/`)).toEqual([{ status: "closed" }]);
});

test("an event the user can't reach shows a way back", async () => {
  stubApi({});
  renderAt("/events/nope");
  expect(await screen.findByRole("link", { name: "Go back to Events" })).toBeInTheDocument();
});
