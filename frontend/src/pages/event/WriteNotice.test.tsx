import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { TimelineEntry } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { WriteButtons } from "./EventDrafts";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const record = (id: string, title: string, isPrivate = false): TimelineEntry => ({
  id, kind: "email", date: "2026-12-14", title, body: "", responds_to_id: null, status: null, private: isPrivate,
});

function stub() {
  return stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`POST ${P}/events/e1/drafts/`]: { id: "d1", kind: "notice" },
    [`GET ${P}/drafts/d1/`]: { id: "d1", kind: "notice", status: "writing" },
  });
}

test("Write notice says what a notice protects and starts a notice", async () => {
  const api = stub();
  renderInProject(<WriteButtons eventId="e1" />);
  expect(screen.getByText("A notice protects your right to more time or money. You don't have to claim later.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Write notice" }));
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "notice", required_item_ids: [] }]);
});

test("records chosen to be included go with the request, and private ones aren't offered", async () => {
  const api = stub();
  renderInProject(<WriteButtons eventId="e1" records={[record("r1", "TC-1 gearbox"), record("r2", "My notes", true)]} />);
  await userEvent.click(screen.getByRole("button", { name: "Choose records that must be included (optional)" }));
  expect(screen.queryByText(/My notes/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("checkbox", { name: /TC-1 gearbox/ }));
  expect(screen.getByRole("button", { name: "1 record must be included" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Write claim" }));
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "claim", required_item_ids: ["r1"] }]);
});
