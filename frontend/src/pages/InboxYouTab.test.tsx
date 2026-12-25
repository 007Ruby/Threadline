import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const sent = (id: string, extra: Partial<Item> = {}): Item => ({
  id, type: "email", title: `Sent ${id}`, body: `Body ${id}`, occurred_on: "2026-12-04", added_at: "", event_id: null,
  event_title: null, tab: "you", suggestion: null, not_relevant: false,
  email: { direction: "sent", from: "Ruby <ruby@example.com>", to: ["o@engineer.example"], cc: [], attachments: [] }, ...extra,
});

function setup(items: Item[], routes: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${P}/items/`]: items,
    [`GET ${P}/events/`]: [{ id: "e1", title: "Groundwater" }],
    [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 0, due_soon: 0 },
    ...routes,
  });
}

const reader = () => screen.getByRole("region", { name: "Open item" });

afterEach(() => vi.unstubAllGlobals());

test("the You tab counts and lists the emails you sent", async () => {
  setup([sent("a"), sent("b", { event_id: "e1", event_title: "Groundwater" })]);
  renderInProject(<InboxPage />);
  const tab = await screen.findByRole("tab", { name: /You/ });
  expect(tab).toHaveTextContent("You 2");
  await userEvent.click(tab);
  expect(screen.getByRole("button", { name: /Sent a/ })).toHaveTextContent("Not filed yet");
  expect(screen.getByRole("button", { name: /Sent b/ })).toHaveTextContent("Groundwater");
  expect(screen.getByRole("button", { name: /Sent a/ })).toHaveTextContent("To o@engineer.example");
});

test("your email's suggested event is ticked and filed like any other", async () => {
  const suggestion = { id: "s1", type: "existing_event" as const, reason: "It replies to their letter.", event_id: "e1", event_title: "Groundwater", title: "", description: "", occurred_on: null };
  const api = setup([sent("a", { suggestion })], { [`POST ${P}/items/a/link/`]: {} });
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByText("It replies to their letter.")).toBeInTheDocument();
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1"], private: false }]);
});

test("a filed email of yours can be removed from its event or set aside", async () => {
  const api = setup(
    [sent("a", { event_id: "e1", event_title: "Groundwater", events: [{ id: "e1", title: "Groundwater" }] })],
    { [`POST ${P}/items/a/unlink/`]: {}, [`POST ${P}/items/a/not-relevant/`]: {} },
  );
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  await userEvent.click(within(reader()).getByRole("button", { name: "Remove from Groundwater" }));
  await userEvent.click(within(reader()).getByRole("button", { name: "Mark not relevant" }));
  expect(api.sent(`POST ${P}/items/a/unlink/`)).toEqual([{ event_id: "e1" }]);
  expect(api.sent(`POST ${P}/items/a/not-relevant/`)).toHaveLength(1);
});

test("your email set aside stays in You and can be marked relevant", async () => {
  const api = setup([sent("a", { not_relevant: true })], { [`POST ${P}/items/a/relevant/`]: {} });
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByRole("button", { name: /Sent a/ })).toHaveTextContent("Not relevant");
  await userEvent.click(screen.getByRole("button", { name: "Mark relevant" }));
  expect(api.sent(`POST ${P}/items/a/relevant/`)).toHaveLength(1);
});
