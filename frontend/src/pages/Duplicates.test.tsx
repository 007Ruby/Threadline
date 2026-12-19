import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { DuplicateMatch, Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const EXACT: DuplicateMatch = { item_id: "e3", title: "IPC 7 deductions", how: "exact", owner: "Ruby", events: [{ id: "e1", title: "IPC 7 certified short" }] };
const item = (extra: Partial<Item>): Item => ({
  id: "n1", type: "email", title: "IPC 7 deductions", body: "AED 320,000 released.", occurred_on: "2026-12-16", added_at: "", event_id: null,
  event_title: null, tab: "action", email: null, suggestion: null, mine: true, ...extra,
});
const reader = () => screen.getByRole("region", { name: "Open item" });

function setup(found: Item, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${P}/items/`]: [found],
    [`GET ${P}/events/`]: [{ id: "e1", title: "IPC 7 certified short" }, { id: "e2", title: "Groundwater" }],
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 },
    ...extra,
  });
}

afterEach(() => vi.unstubAllGlobals());

test("a copy says who filed it where, and Not needed sets it aside", async () => {
  const api = setup(item({ duplicate: EXACT }), { [`POST ${P}/items/n1/duplicate/`]: {} });
  renderInProject(<InboxPage />, "/?item=n1");
  const note = await within(await screen.findByRole("region", { name: "Open item" })).findByRole("note");
  expect(note).toHaveTextContent("Ruby already filed this email under IPC 7 certified short.");
  await userEvent.click(within(note).getByRole("button", { name: "Not needed" }));
  expect(api.sent(`POST ${P}/items/n1/duplicate/`)).toEqual([{ of: "e3" }]);
  expect(await screen.findByText("Set aside as a copy of “IPC 7 deductions”.")).toBeInTheDocument();
});

test("File anyway ticks the original's events and leaves the choice to the person", async () => {
  const api = setup(item({ duplicate: EXACT }), { [`POST ${P}/items/n1/link/`]: {} });
  renderInProject(<InboxPage />, "/?item=n1");
  await screen.findByText("AED 320,000 released.");
  await userEvent.click(within(reader()).getByRole("button", { name: "File anyway" }));
  expect(within(reader()).queryByText(/already filed this email/)).not.toBeInTheDocument();
  expect(within(reader()).getByRole("checkbox", { name: "IPC 7 certified short" })).toBeChecked();
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/n1/link/`)).toEqual([{ event_ids: ["e1"], private: false }]);
});

test("a forwarded copy is described as one", async () => {
  setup(item({ title: "FW: Level 12 transfer slab", duplicate: { ...EXACT, how: "forwarded", title: "Level 12 transfer slab", events: [] } }));
  renderInProject(<InboxPage />, "/?item=n1");
  await screen.findByText("AED 320,000 released.");
  expect(within(reader()).getByRole("note")).toHaveTextContent("This looks like a forwarded copy of “Level 12 transfer slab”, which Ruby filed.");
});

test("a copy set aside says what it copies", async () => {
  setup(item({ tab: "not_relevant", not_relevant: true, duplicate_of: { item_id: "e3", title: "IPC 7 deductions" } }));
  renderInProject(<InboxPage />, "/?item=n1");
  await screen.findByText("AED 320,000 released.");
  expect(within(reader()).getByText("Not needed: a copy of “IPC 7 deductions”.")).toBeInTheDocument();
});
