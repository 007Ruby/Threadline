import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventsPage } from "./EventsPage";

const P = "/api/projects/p1";
const base = { description: "", occurred_on: null, status: "open", item_count: 1, next_due: null };
const EVENTS = [
  { ...base, id: "e1", title: "Crane breakdown", last_activity: "2026-12-10T12:00:00Z", suggestion_count: 0 },
  { ...base, id: "e2", title: "Access road closure", last_activity: "2026-12-01T12:00:00Z", suggestion_count: 1 },
  { ...base, id: "e3", title: "Level 12 drawings", last_activity: "2026-12-05T12:00:00Z", suggestion_count: 2 },
];

function renderList() {
  stubApi({ [`GET ${P}/events/`]: EVENTS });
  renderInProject(<Routes><Route path="/events" element={<EventsPage />} /></Routes>, "/events");
}

test("cards say how many suggestions are waiting", async () => {
  renderList();
  const road = await screen.findByRole("link", { name: /Access road closure/ });
  expect(within(road).getByText("1 suggestion to review")).toBeInTheDocument();
  expect(within(screen.getByRole("link", { name: /Level 12/ })).getByText("2 suggestions to review")).toBeInTheDocument();
  expect(within(screen.getByRole("link", { name: /Crane/ })).queryByText(/to review/)).not.toBeInTheDocument();
});

test("a card with suggestions opens the event at them", async () => {
  renderList();
  expect(await screen.findByRole("link", { name: /Access road closure/ })).toHaveAttribute("href", "/events/e2#suggestions");
  expect(screen.getByRole("link", { name: /Crane/ })).toHaveAttribute("href", "/events/e1");
});

test("events needing review can be sorted first", async () => {
  renderList();
  await userEvent.click(await screen.findByRole("button", { name: "Needs review first" }));
  const titles = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
  expect(titles).toEqual(["Level 12 drawings", "Access road closure", "Crane breakdown"]);
});
