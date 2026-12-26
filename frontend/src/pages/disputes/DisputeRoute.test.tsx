import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { DisputeRoute } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { DisputeRouteCheck, DisputeRouteSection } from "./DisputeRoute";

const D = "/api/projects/p1/dispute-route/";
afterEach(() => vi.unstubAllGlobals());

const clause = { chunk_id: "c1", label: "PC-20.2 to 20.6", quote: "settled amicably within thirty (30) days" };
const suggested = { steps: ["notice", "talks", "final"] as const, decider: "", final: "arbitration", labels: ["A written notice of dispute", "Talks to settle it", "Arbitration"], reason: "The dispute board is deleted.", clause };
const route = (overrides: Partial<Record<keyof DisputeRoute, unknown>> = {}) => ({ status: "to_check", route: null, clause: null, entered_by_hand: false, confirmed_by: null, can_edit: true, suggested, ...overrides });
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("the steps read from the contract are shown with its own words, and one click accepts them", async () => {
  const api = stubApi({ [`GET ${D}`]: route(), [`POST ${D}agree/`]: route() });
  renderInProject(<DisputeRouteCheck />);
  const box = await screen.findByRole("group", { name: "Check how your contract settles a dispute" });
  expect(within(box).getAllByRole("listitem").map((step) => step.textContent)).toEqual(suggested.labels);
  expect(within(box).getByRole("link", { name: "PC-20.2 to 20.6" })).toHaveAttribute("href", `/contract?chunk=c1&quote=${encodeURIComponent(clause.quote)}`);
  await press("Yes");
  expect(api.sent(`POST ${D}agree/`)).toHaveLength(1);
});

test("a manager can change them, in the contract's own order", async () => {
  const api = stubApi({ [`GET ${D}`]: route(), [`PATCH ${D}`]: route() });
  renderInProject(<DisputeRouteCheck />);
  await screen.findByRole("group", { name: "Check how your contract settles a dispute" });
  await press("Change it");
  await press("Add: someone decides it");
  await userEvent.selectOptions(screen.getByLabelText("Who decides it?"), "The Engineer");
  await press("Move “Someone decides it” up");
  await press("Remove “A written notice of dispute”");
  await userEvent.selectOptions(screen.getByLabelText("Where is it finally decided?"), "Court");
  await press("Save");
  expect(api.sent(`PATCH ${D}`)).toEqual([{ steps: ["decision", "talks", "final"], decider: "engineer", final: "court" }]);
});

test("with nothing read, it's never filled in with a standard form's steps", async () => {
  stubApi({ [`GET ${D}`]: route({ status: "empty", suggested: null }) });
  renderInProject(<DisputeRouteCheck />);
  await screen.findByText(/doesn't know yet, and contracts differ/);
  await press("Add the steps");
  expect(screen.queryAllByRole("listitem")).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
});

test("it stays away once accepted, and Settings keeps it with who accepted it", async () => {
  stubApi({ [`GET ${D}`]: route({ status: "confirmed", route: suggested, clause, suggested: null, confirmed_by: "Ruby" }) });
  renderInProject(<><DisputeRouteCheck /><DisputeRouteSection /></>);
  const section = await screen.findByRole("region", { name: "How a dispute is settled" });
  expect(section).toHaveTextContent("Accepted by Ruby");
  expect(within(section).getByRole("button", { name: "Edit" })).toBeInTheDocument();
  expect(screen.queryByRole("group", { name: "Check how your contract settles a dispute" })).not.toBeInTheDocument();
});

test("someone who can't edit can still accept what was read, but not a change", async () => {
  stubApi({ [`GET ${D}`]: route({ can_edit: false, status: "change_suggested", route: { ...suggested, labels: ["Court"] } }) });
  renderInProject(<DisputeRouteSection />);
  expect(await screen.findByText("The contract says:")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBe(screen.queryByRole("button", { name: "What's a dispute?" }));
});
