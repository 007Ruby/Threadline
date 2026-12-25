import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Issue } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { Issues } from "./Issues";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const issue = (stage: string, overrides: Partial<Issue> = {}): Issue => ({
  id: "i1", kind: "notice", kind_label: "Notice and claim", stage, next_step: "Next.",
  steps: ["notice", "want_claim", "detailed_claim", "interim", "final_claim", "reply", "settled"].map((key) => ({ key, label: key, done: false, current: key === stage })),
  aware_on: "2026-12-09", aware_confirmed: true, wants_claim: true, rejection_disputed: false, outcome: null, outcome_label: null,
  settled_by: null, settled_on: null, rule_needed: null, due: [], effects_ended_on: null, ...overrides,
});

function show(found: Issue) {
  return stubApi({
    [`GET ${P}/events/e1/issues/`]: { issues: [found], all_settled: false },
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`POST ${P}/events/e1/milestones/`]: {},
  });
}

test("while the effects continue, the end date can be recorded", async () => {
  const api = show(issue("interim"));
  renderInProject(<Issues eventId="e1" eventOpen onClose={() => {}} />);
  await userEvent.clear(await screen.findByLabelText("Effects ended on"));
  await userEvent.type(screen.getByLabelText("Effects ended on"), "2027-03-03");
  await userEvent.click(screen.getByRole("button", { name: "Record that the effects ended" }));
  expect(api.sent(`POST ${P}/events/e1/milestones/`)).toEqual([{ kind: "effects_ended", on_date: "2027-03-03" }]);
});

test("once they've ended, the date shows and the final claim is next", async () => {
  show(issue("final_claim", { effects_ended_on: "2027-03-03", next_step: "The effects have ended. Write and send the final claim." }));
  renderInProject(<Issues eventId="e1" eventOpen onClose={() => {}} />);
  expect(await screen.findByText("Effects ended 03 Mar 2027.")).toBeInTheDocument();
  expect(screen.getByText("The effects have ended. Write and send the final claim.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Record that the effects ended" })).not.toBeInTheDocument();
});
