import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const item = (id: string, tab: Item["tab"], extra: Partial<Item> = {}): Item => ({
  id, type: "manual", title: `Record ${id}`, body: `Body ${id}`, occurred_on: "2026-11-04", added_at: "", event_id: null, event_title: null, tab,
  email: null, suggestion: null, ...extra,
});

function setup(items: Item[], extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${P}/items/`]: items,
    [`GET ${P}/events/`]: [{ id: "e1", title: "Drawings delay" }, { id: "e2", title: "Crane breakdown" }],
    [`GET ${P}/brief/`]: { new_today: 2, decisions_needed: 3, due_soon: 1 },
    ...extra,
  });
}

const reader = () => screen.getByRole("region", { name: "Open item" });

afterEach(() => vi.unstubAllGlobals());

test("shows the brief from the server", async () => {
  setup([]);
  renderInProject(<InboxPage />);
  expect(await screen.findByText("3 to sort · 2 new today · 1 due in the next 7 days")).toBeInTheDocument();
});

test("tabs filter items by the server's tab", async () => {
  setup([item("a", "action"), item("b", "filed")]);
  renderInProject(<InboxPage />);
  expect(await screen.findByRole("button", { name: /Record a/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Record b/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: /Filed/ }));
  expect(screen.getByRole("button", { name: /Record b/ })).toBeInTheDocument();
});

test("ticking an event files nothing until File is selected", async () => {
  const api = setup([item("a", "action")], { [`POST ${P}/items/a/link/`]: {} });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Record a/ }));
  await userEvent.click(within(reader()).getByRole("checkbox", { name: "Drawings delay" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([]);
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1"], private: false }]);
});

test("a new event is made on its own page for this item", async () => {
  setup([item("a", "action")]);
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Record a/ }));
  expect(within(reader()).getByRole("link", { name: "New event" })).toHaveAttribute("href", "/events/new?item=a");
});

test("a suggested event is ticked and filed with one click", async () => {
  const suggestion = { id: "s1", type: "existing_event" as const, reason: "Same drawings.", event_id: "e1", event_title: "Drawings delay", title: "", description: "", occurred_on: null };
  const api = setup([item("a", "action", { suggestion })], { [`POST ${P}/items/a/link/`]: {} });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Suggested: Drawings delay/ }));
  expect(screen.getByText("Same drawings.")).toBeInTheDocument();
  expect(within(reader()).getByRole("checkbox", { name: /Drawings delay/ })).toBeChecked();
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e1"], private: false }]);
});

test("after filing, a toast confirms it and the next item opens", async () => {
  let linked = false;
  const b = item("b", "action");
  setup([], {
    // After the save, the server returns the item in Filed, which removes it from Action required.
    [`GET ${P}/items/`]: () => (linked ? [item("a", "filed", { event_id: "e1", event_title: "Drawings delay" }), b] : [item("a", "action"), b]),
    [`POST ${P}/items/a/link/`]: () => {
      linked = true;
      return {};
    },
  });
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Body a");
  await userEvent.click(within(reader()).getByRole("checkbox", { name: "Drawings delay" }));
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(await screen.findByText("Filed under Drawings delay.")).toBeInTheDocument();
  expect(await screen.findByText("Body b")).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: /Action required/ })).toHaveAttribute("aria-selected", "true");
});

test("a suggested new event links to its prefilled form", async () => {
  const suggestion = { id: "s1", type: "new_event" as const, reason: "Nothing fits.", event_id: null, event_title: null, title: "Groundwater at Building D", description: "", occurred_on: null, cause: "site_conditions" as const, cause_label: "Site conditions", cause_quote: "water at -4.2 m" };
  setup([item("a", "action", { suggestion })]);
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Suggested new event/ }));
  expect(screen.getByText("Groundwater at Building D")).toBeInTheDocument();
  expect(screen.getByText(/· Site conditions/)).toBeInTheDocument();
  expect(screen.getByText("water at -4.2 m")).toBeInTheDocument();
  expect(within(reader()).getByRole("link", { name: "Review suggested event" })).toHaveAttribute("href", "/events/new?item=a");
  expect(within(reader()).queryByRole("checkbox", { checked: true })).not.toBeInTheDocument();
});

test("returning from a new event ticks it, ready to file", async () => {
  const api = setup([item("a", "action")], { [`POST ${P}/items/a/link/`]: {} });
  renderInProject(<InboxPage />, "/?item=a&event=e2");
  expect(await screen.findByText(/Created and ticked below/)).toBeInTheDocument();
  expect(within(reader()).getByRole("checkbox", { name: "Crane breakdown" })).toBeChecked();
  await userEvent.click(within(reader()).getByRole("button", { name: "File" }));
  expect(api.sent(`POST ${P}/items/a/link/`)).toEqual([{ event_ids: ["e2"], private: false }]);
});

test("an email the AI filed as not relevant shows why and can be moved back", async () => {
  const suggestion = { id: "s1", type: "not_relevant" as const, reason: "A marketing email.", event_id: null, event_title: null, title: "", description: "", occurred_on: null };
  const api = setup([item("a", "not_relevant", { suggestion })], { [`POST ${P}/items/a/relevant/`]: {} });
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByText("A marketing email.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Move back to Action required" }));
  expect(api.sent(`POST ${P}/items/a/relevant/`)).toHaveLength(1);
});

test("emails show who sent them, to whom, and their attachments", async () => {
  const email = { direction: "received" as const, from: "Omar <o@engineer.example>", to: ["commercial@buildco.example"], cc: [], attachments: ["IPC-6.pdf"] };
  setup([item("a", "action", { type: "email", email })], {});
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByText(/^Received from Omar <o@engineer.example> to commercial@buildco.example/)).toBeInTheDocument();
  expect(within(reader()).getByText("IPC-6.pdf")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Omar/ })).toBeInTheDocument();
});

test("marking not relevant calls the API", async () => {
  const api = setup([item("a", "action")], { [`POST ${P}/items/a/not-relevant/`]: {} });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Record a/ }));
  await userEvent.click(screen.getByRole("button", { name: "Mark not relevant" }));
  expect(api.sent(`POST ${P}/items/a/not-relevant/`)).toHaveLength(1);
});

test("adding a record sends its details", async () => {
  const api = setup([], { [`POST ${P}/items/`]: {} });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Add a record" }));
  await userEvent.type(screen.getByLabelText("Title"), "Site note");
  await userEvent.click(screen.getByRole("button", { name: "Add record" }));
  expect(api.sent(`POST ${P}/items/`)[0]).toMatchObject({ title: "Site note" });
});

test("a deep link opens the item in its tab", async () => {
  setup([item("a", "filed", { event_id: "e1", event_title: "Drawings delay" })]);
  renderInProject(<InboxPage />, "/?item=a");
  expect(await screen.findByText("Body a")).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: /Filed/ })).toHaveAttribute("aria-selected", "true");
});

test("a script in a title is shown as text, not run", async () => {
  setup([item("a", "action", { title: "<img src=x onerror=alert(1)>" })]);
  renderInProject(<InboxPage />);
  expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  expect(document.querySelector("img")).toBeNull();
});

test("a failed load shows an error", async () => {
  stubApi({});
  renderInProject(<InboxPage />);
  expect(await screen.findByRole("alert")).toBeInTheDocument();
});
