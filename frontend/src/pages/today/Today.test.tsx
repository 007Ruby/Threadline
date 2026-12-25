import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { SuggestionCard, TodayItem } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { TodayPage } from "./TodayPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const card = (overrides: Partial<SuggestionCard> = {}): SuggestionCard => ({
  id: "s1", type: "notice_needed", title: "Give notice", action: "Start the notice", small: false,
  reason: "The breakdown delays lifting.", new_evidence: "", event: { id: "e1", title: "Crane breakdown" }, issue_id: null,
  sources: [{ item_id: "i1", title: "TC-1 gearbox failed", date: "2026-12-09", quote: "slewing gearbox failed" }],
  clause: { chunk_id: "c1", label: "General Conditions, 20.1", quote: "not later than 28 days" }, changes: [],
  edits: [{ key: "aware_on", label: "When you became aware", kind: "date", value: null, ai_value: "2026-12-09" }],
  edited: false, due_date: null, can_remind: true, remind_at: null,
  dismiss_reasons: [{ id: "already_done", label: "Already done" }, { id: "doesnt_affect_us", label: "Doesn't affect us" }],
  ...overrides,
});
const deadline = (id: string, pinned: boolean): TodayItem => ({
  kind: "deadline", id, title: `Due ${id}`, due_date: "2026-12-01", event: { id: "e1", title: "Crane" }, overdue: pinned, contract: false, pinned,
});

function show(items: TodayItem[], small: unknown[] = [], extra: Record<string, unknown> = {}) {
  return stubApi({ [`GET ${P}/today/`]: { items, shown: 5, small }, ...extra });
}

test("up to five show, overdue ones always, and the rest behind Show more", async () => {
  show([deadline("a", true), ...["b", "c", "d", "e", "f"].map((id) => deadline(id, false)), deadline("g", true)]);
  renderInProject(<TodayPage />);
  expect(await screen.findByText("Due a")).toBeInTheDocument();
  expect(screen.getByText("Due g")).toBeInTheDocument();
  expect(screen.queryByText("Due f")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show 1 more" }));
  expect(screen.getByText("Due f")).toBeInTheDocument();
});

test("Why? shows the exact clause and the email", async () => {
  show([{ kind: "suggestion", pinned: false, ...card() }]);
  renderInProject(<TodayPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Why?" }));
  const why = screen.getByRole("dialog", { name: "Why Threadline suggests this" });
  expect(why).toHaveTextContent("“not later than 28 days”");
  expect(screen.getByRole("link", { name: "TC-1 gearbox failed" })).toHaveAttribute("href", "/?item=i1");
});

test("Edit offers only a date picker, and is saved as chosen", async () => {
  const api = show([{ kind: "suggestion", pinned: false, ...card() }], [], { [`POST ${P}/suggestions/s1/edit/`]: { card: card() } });
  renderInProject(<TodayPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("When you became aware"));
  await userEvent.type(screen.getByLabelText("When you became aware"), "2026-12-10");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/suggestions/s1/edit/`)).toEqual([{ values: { aware_on: "2026-12-10" } }]);
});

test("an edited card shows the AI's value beside yours, with undo", async () => {
  const edited = card({ edits: [{ key: "aware_on", label: "When you became aware", kind: "date", value: "2026-12-10", ai_value: "2026-12-09" }], edited: true });
  show([{ kind: "suggestion", pinned: false, ...edited }]);
  renderInProject(<TodayPage />);
  expect(await screen.findByText(/Threadline suggested 09 Dec 2026, you chose 10 Dec 2026/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
});

test("Already done asks for the date", async () => {
  const api = show([{ kind: "suggestion", pinned: false, ...card() }], [], { [`POST ${P}/suggestions/s1/dismiss/`]: { card: card() } });
  renderInProject(<TodayPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Dismiss" }));
  await userEvent.click(screen.getByRole("button", { name: "Already done" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/suggestions/s1/dismiss/`)[0]).toMatchObject({ reason: "already_done" });
});

test("an out-of-date card shows the difference with a tick each", async () => {
  const api = show([{ kind: "suggestion", pinned: false, ...card({ type: "out_of_date", title: "Threadline is out of date", action: "Update", edits: [],
    changes: [{ field: "effects_ended_on", label: "Effects ended", current: "ongoing", proposed: "2027-03-03" }] }) }], [], { [`POST ${P}/suggestions/s1/accept/`]: { card: card() } });
  renderInProject(<TodayPage />);
  expect(await screen.findByText("Effects ended: Threadline says ongoing → Email says 03 Mar 2027")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Update" }));
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ ticked: ["effects_ended_on"] }]);
});

test("small updates are accepted together", async () => {
  const api = show([], [{ kind: "filing", id: "f1", item: { id: "i9", title: "Minutes" }, event: { id: "e1", title: "Crane" } }], {
    [`POST ${P}/items/i9/link/`]: {},
  });
  renderInProject(<TodayPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Accept all" }));
  expect(api.sent(`POST ${P}/items/i9/link/`)).toEqual([{ event_id: "e1" }]);
});

test("a contract deadline card offers no Remind me later", async () => {
  show([{ kind: "suggestion", pinned: false, ...card({ type: "detailed_claim_due", can_remind: false }) }]);
  renderInProject(<TodayPage />);
  await screen.findByText("Give notice");
  expect(screen.queryByRole("button", { name: "Remind me later" })).not.toBeInTheDocument();
});
