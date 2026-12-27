import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventsPage } from "./EventsPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const row = (id: string, title: string, extra = {}) => ({
  id, title, description: "", occurred_on: null, status: "open", item_count: 1, last_activity: "2026-12-01T12:00:00Z", next_due: null, ...extra,
});

test("each event is one row, and closed ones come last however it's sorted", async () => {
  stubApi({ [`GET ${P}/events/`]: [row("c", "Closed", { status: "closed", next_due: "2020-01-01" }), row("a", "Crane", { next_due: "2030-01-01" }), row("b", "Water")] });
  renderInProject(<EventsPage />, "/events");
  const titles = () => screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
  expect(await screen.findAllByRole("listitem")).toHaveLength(3);
  expect(titles().at(-1)).toBe("Closed");
  await userEvent.click(screen.getByRole("button", { name: "Next due date" }));
  expect(titles()).toEqual(["Crane", "Water", "Closed"]);
});

test("an event with nothing due says nothing about it", async () => {
  stubApi({ [`GET ${P}/events/`]: [row("b", "Water")] });
  renderInProject(<EventsPage />, "/events");
  expect(within(await screen.findByRole("link", { name: /Water/ })).queryByText(/due/i)).not.toBeInTheDocument();
});

test("the list filters by what caused each event, and says where a variation is at", async () => {
  stubApi({ [`GET ${P}/events/`]: [row("a", "Lobby stone", { type: "variation", where: "Not agreed" }), row("b", "Storm", { type: "other", type_name: "Storm damage" }), row("c", "North gate shut", { type: "access_delay" })] });
  renderInProject(<EventsPage />, "/events");
  expect(await screen.findByRole("link", { name: /Lobby stone/ })).toHaveTextContent("Variation · Not agreed");
  expect(screen.getByRole("link", { name: /Storm/ })).toHaveTextContent("Storm damage");
  const filter = within(screen.getByRole("group", { name: "Filter by type" }));
  expect(filter.getAllByRole("button").map((chip) => chip.textContent)).toEqual(["All 3", "Variation 1", "Access delay 1", "Information delay 0", "Site conditions 0", "Other 1"]);
  await userEvent.click(filter.getByRole("button", { name: "Other 1" }));
  expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual(["Storm"]);
  await userEvent.click(filter.getByRole("button", { name: "Site conditions 0" }));
  expect(screen.getByText("No Site conditions events yet.")).toBeInTheDocument();
  await userEvent.click(filter.getByRole("button", { name: "All 3" }));
  expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(3);
});

test("a new event opens its own form", async () => {
  stubApi({ [`GET ${P}/events/`]: [] });
  renderInProject(<EventsPage />, "/events");
  expect(await screen.findByRole("link", { name: "New event" })).toHaveAttribute("href", "/events/new");
});
