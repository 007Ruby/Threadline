import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { TodayItem } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { TodayPage } from "./TodayPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const item = (id: string, overrides: Partial<TodayItem> = {}): TodayItem => ({
  id, title: `Thing ${id}`, text: "Details.", due_date: null, overdue: false, more: 0, event: { id: `e${id}`, title: `Event ${id}` }, ...overrides,
});

function show(items: TodayItem[], small: unknown[] = [], extra: Record<string, unknown> = {}, asked: unknown[] = []) {
  return stubApi({ [`GET ${P}/today/`]: { items, shown: 5, small, asked }, ...extra });
}

test("each event and payment is one link, with its most urgent thing", async () => {
  show([
    item("1", { title: "October payment", due_date: "2020-01-01", overdue: true, event: undefined as never, payment: { id: "o1", title: "October payment", month: "October" } }),
    item("2", { title: "Send the records", more: 2 }),
  ]);
  renderInProject(<TodayPage />);
  expect(await screen.findByText("2 things need you, and 1 is late.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: /^October payment \d+ days late$/ })).toHaveClass("due-text");
  expect(screen.getByRole("link", { name: "Open October payment" })).toHaveAttribute("href", "/payments?payment=o1");
  expect(screen.getByRole("link", { name: "Open Event 2" })).toHaveAttribute("href", "/events/e2");
  expect(screen.getByText(/There are 2 more things to look at there/)).toBeInTheDocument();
});

test("five show, everything late always does, and the rest are behind Show more", async () => {
  show([...["1", "2", "3", "4", "5", "6"].map((id) => item(id, { overdue: true })), item("7")]);
  renderInProject(<TodayPage />);
  expect(await screen.findByRole("heading", { name: "Thing 6" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Thing 7" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show 1 more" }));
  expect(screen.getByRole("heading", { name: "Thing 7" })).toBeInTheDocument();
});

test("a quiet day says so, and a colleague's question still shows", async () => {
  show([], [], {}, [{ rule: "notice", label: "Notice", asked_by: "Noor" }]);
  renderInProject(<TodayPage />);
  expect(await screen.findByText("Nothing needs you right now.")).toBeInTheDocument();
  expect(screen.getByText("Notice, asked by Noor")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open Contract dates" })).toHaveAttribute("href", "/settings?tab=contract-dates");
});

test("an email to file names the email and the event, and files on yes", async () => {
  const api = show([], [{ kind: "filing", id: "f1", reason: "It mentions EI-047.", item: { id: "i9", title: "Minutes", date: "2026-12-14" }, event: { id: "e1", title: "Crane" } }], {
    [`POST ${P}/items/i9/link/`]: {},
  });
  renderInProject(<TodayPage />);
  const update = await screen.findByRole("article", { name: "File this email under “Crane”?" });
  expect(within(update).getByRole("link", { name: "Minutes" })).toHaveAttribute("href", "/?item=i9");
  expect(within(update).getByRole("link", { name: "Choose somewhere else" })).toHaveAttribute("href", "/?item=i9");
  await userEvent.click(within(update).getByRole("button", { name: "Yes, file it" }));
  expect(api.sent(`POST ${P}/items/i9/link/`)).toEqual([{ event_id: "e1" }]);
});
