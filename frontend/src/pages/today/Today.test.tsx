import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { TodayItem } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { TodayPage } from "./TodayPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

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

test("small updates are accepted together", async () => {
  const api = show([], [{ kind: "filing", id: "f1", item: { id: "i9", title: "Minutes" }, event: { id: "e1", title: "Crane" } }], {
    [`POST ${P}/items/i9/link/`]: {},
  });
  renderInProject(<TodayPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Accept all" }));
  expect(api.sent(`POST ${P}/items/i9/link/`)).toEqual([{ event_id: "e1" }]);
});
