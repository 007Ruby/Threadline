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

test("the new event form stays out of the way until it's wanted", async () => {
  stubApi({ [`GET ${P}/events/`]: [] });
  renderInProject(<EventsPage />, "/events");
  await userEvent.click(await screen.findByRole("button", { name: "New event" }));
  expect(screen.getByLabelText("New event title")).toHaveFocus();
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByLabelText("New event title")).not.toBeInTheDocument();
});
