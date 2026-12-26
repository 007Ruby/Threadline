import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const EVENTS = [{ id: "e1", title: "Groundwater" }, { id: "e2", title: "EI-044" }, { id: "e3", title: "IPC 7" }];
const item = (id: string, extra: Partial<Item> = {}): Item => ({
  id, type: "manual", title: `Record ${id}`, body: `Body ${id}`, occurred_on: "2026-12-10", added_at: "", event_id: null, event_title: null,
  tab: "action", email: null, suggestion: null, ...extra,
});
const minutes = {
  id: "s1", type: "existing_event" as const, reason: "Covers both issues.", event_id: "e1", event_title: "Groundwater", title: "",
  description: "", occurred_on: null, events: [{ id: "e1", title: "Groundwater" }, { id: "e2", title: "EI-044" }],
};

function setup(items: Item[], routes: Record<string, unknown> = {}, events: unknown[] = EVENTS) {
  return stubApi({
    [`GET ${P}/items/`]: items,
    [`GET ${P}/events/`]: events,
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: items.length, due_soon: 0 },
    [`POST ${P}/items/a/link/`]: {},
    [`POST ${P}/items/a/unlink/`]: {},
    [`POST ${P}/items/a/not-relevant/`]: {},
    [`POST ${P}/items/a/relevant/`]: {},
    ...routes,
  });
}

const reader = () => screen.getByRole("region", { name: "Open item" });

afterEach(() => vi.unstubAllGlobals());

test("a summary's suggested events are all ticked and filed together", async () => {
  const api = setup([item("a", { suggestion: minutes })]);
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByRole("button", { name: /Suggested: Groundwater \+1/ })).toBeInTheDocument();
  expect(within(reader()).getByText(/They're ticked below/)).toBeInTheDocument();
  expect(within(reader()).getByRole("checkbox", { name: /Groundwater/ })).toBeChecked();
  expect(within(reader()).getByRole("checkbox", { name: /EI-044/ })).toBeChecked();
  await userEvent.click(within(reader()).getByRole("checkbox", { name: /IPC 7/ }));
  await userEvent.click(within(reader()).getByRole("button", { name: "File in 3 places" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1", "e2", "e3"], private: false }]);
  expect(await screen.findByText("Filed under Groundwater and 2 more.")).toBeInTheDocument();
});

test("undo puts an unfiled item back", async () => {
  const api = setup([item("a", { suggestion: minutes })]);
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  await userEvent.click(within(reader()).getByRole("button", { name: "File in 2 places" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/items/a/unlink/`)).toEqual([{}]);
});

test("removing one event keeps the others, and undo refiles it", async () => {
  const filed = item("a", { tab: "filed", event_id: "e1", event_title: "Groundwater", events: EVENTS.slice(0, 2) });
  const api = setup([filed]);
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  const chip = within(reader()).getByRole("button", { name: "Remove from Groundwater" });
  expect(within(reader()).getByRole("link", { name: "EI-044" })).toHaveAttribute("href", "/events/e2");
  await userEvent.click(chip);
  expect(api.sent(`POST ${P}/items/a/unlink/`)).toEqual([{ event_id: "e1" }]);
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1", "e2"], private: false }]);
});

test("J and K move through the list, N sets the open item aside and Enter files it", async () => {
  const api = setup([item("a", { suggestion: minutes }), item("b")]);
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  await userEvent.keyboard("j");
  expect(screen.getByRole("button", { name: /Record b/ })).toHaveAttribute("aria-current", "true");
  await userEvent.keyboard("k");
  expect(screen.getByRole("button", { name: /Record a/ })).toHaveAttribute("aria-current", "true");
  await userEvent.keyboard("{Enter}");
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1", "e2"], private: false }]);
  await userEvent.click(screen.getByRole("button", { name: /Record a/ }));
  await userEvent.keyboard("n");
  expect(api.sent(`POST ${P}/items/a/not-relevant/`)).toHaveLength(1);
});

test("typing in a field never triggers a shortcut", async () => {
  const api = setup([item("a")], {}, Array.from({ length: 9 }, (_, n) => ({ id: `e${n}`, title: `Event ${n}` })));
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  await userEvent.type(within(reader()).getByRole("searchbox", { name: "Find an event, variation or payment" }), "n8");
  expect(api.sent(`POST ${P}/items/a/not-relevant/`)).toEqual([]);
  const picker = () => within(within(reader()).getByRole("group", { name: "File under an event" }));
  expect(picker().queryAllByRole("checkbox")).toHaveLength(0);
  await userEvent.clear(within(reader()).getByRole("searchbox"));
  await userEvent.type(within(reader()).getByRole("searchbox"), "8");
  expect(picker().getAllByRole("checkbox").map((box) => box.closest("label")?.textContent)).toEqual(["Event 8"]);
});

test("on a narrow screen the list comes first and the item has a way back", async () => {
  setup([item("a"), item("b")]);
  renderInProject(<InboxPage />);
  await screen.findByRole("button", { name: /Record a/ });
  expect(screen.getByText("Select an item to read it and file it.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Record b/ }));
  await userEvent.click(within(reader()).getByRole("button", { name: "‹ All items" }));
  expect(screen.queryByText("Body b")).not.toBeInTheDocument();
});

test("an emptied Action required tab says everything is sorted", async () => {
  setup([]);
  renderInProject(<InboxPage />);
  expect(await screen.findByText("All sorted. New emails appear here as they arrive.")).toBeInTheDocument();
  // The empty reading pane steps aside, so the message has the whole width.
  expect(screen.getByRole("list", { name: "Items" }).parentElement).toHaveClass("is-empty");
});
