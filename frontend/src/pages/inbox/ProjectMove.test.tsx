import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item, Project } from "../../api/types";
import { PROJECT, renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { InboxPage } from "../InboxPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const other: Project = { ...PROJECT, id: "p2", name: "Reem Gardens" };
const item = (overrides: Partial<Item>): Item => ({
  id: "i1", type: "email", title: "Crane TC-1", body: "Body", occurred_on: "2026-11-03", added_at: "2026-11-03T00:00:00Z",
  event_id: null, event_title: null, tab: "action", email: null, suggestion: null, not_relevant: false, events: [], files: [],
  suspicious_reason: "", references: [], private: false, mine: true, project_id: "p1", project_name: "Marina", ...overrides,
} as Item);

function stub(items: Item[], projects: Project[] = [PROJECT, other], extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${P}/items/`]: items,
    [`GET ${P}/events/`]: [],
    [`GET ${P}/brief/`]: { decisions_needed: 0, new_today: 0, due_soon: 0 },
    "GET /api/projects/": projects,
    ...extra,
  });
}

test("an email waiting for a project opens in Choose a project and asks which", async () => {
  const api = stub([item({ tab: "choose_project" })], [PROJECT, other], {
    "POST /api/items/i1/move/": { leaves: [], blocked: [] },
  });
  renderInProject(<InboxPage />);
  expect(await screen.findByRole("tab", { name: /Choose a project 1/ })).toHaveAttribute("aria-selected", "true");
  await userEvent.click(screen.getByRole("button", { name: /Crane TC-1/ }));
  await userEvent.selectOptions(screen.getByLabelText("Which project is this for?"), "p2");
  expect(api.sent("POST /api/items/i1/move/")[0]).toEqual({ project_id: "p2", preview: true });
});

test("moving a filed email first says which events it leaves", async () => {
  stub([item({ tab: "filed", event_id: "e1", event_title: "Crane breakdown" })], [PROJECT, other], {
    "POST /api/items/i1/move/": { leaves: [{ id: "e1", title: "Crane breakdown" }], blocked: [] },
  });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("tab", { name: /Filed/ }));
  await userEvent.click(screen.getByRole("button", { name: /Crane TC-1/ }));
  await userEvent.selectOptions(screen.getByLabelText("Project"), "p2");
  expect(await screen.findByText("Moving it takes it out of: Crane breakdown.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Move it" })).toBeInTheDocument();
});

test("people with one project see no dropdown and no Choose a project tab", async () => {
  stub([item({})], [PROJECT]);
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Crane TC-1/ }));
  expect(screen.queryByLabelText("Project")).not.toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: /Choose a project/ })).not.toBeInTheDocument();
});

test("an email cited by published work can't be moved", async () => {
  stub([item({})], [PROJECT, other], { "POST /api/items/i1/move/": { leaves: [], blocked: ["Cited by Claim (published version 1)"] } });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Crane TC-1/ }));
  await userEvent.selectOptions(screen.getByLabelText("Project"), "p2");
  expect(await screen.findByRole("alert")).toHaveTextContent("This email can't be moved: Cited by Claim (published version 1).");
});

test("an email for none of your projects can be set aside from Choose a project", async () => {
  const api = stub([item({ tab: "choose_project", project_id: "p2" })], [PROJECT, other], {
    "POST /api/projects/p2/items/i1/not-relevant/": {},
  });
  renderInProject(<InboxPage />);
  await userEvent.click(await screen.findByRole("button", { name: /Crane TC-1/ }));
  await userEvent.click(screen.getByRole("button", { name: "Not relevant" }));
  expect(api.sent("POST /api/projects/p2/items/i1/not-relevant/")).toHaveLength(1);
  expect(await screen.findByText("Marked “Crane TC-1” not relevant.")).toBeInTheDocument();
});
