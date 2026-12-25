import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Issue } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { Issues } from "./Issues";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const steps = (current: string) =>
  ["notice", "want_claim", "detailed_claim", "reply", "settled"].map((key, index, all) => ({
    key, label: key, current: key === current, done: index < all.indexOf(current),
  }));
const issue = (overrides: Partial<Issue>): Issue => ({
  id: "i1", kind: "notice", kind_label: "Notice and claim", stage: "notice", steps: steps("notice"),
  next_step: "Send the notice.", aware_on: "2026-12-09", aware_confirmed: false, wants_claim: null, rejection_disputed: false,
  outcome: null, outcome_label: null, settled_by: null, settled_on: null, rule_needed: null, due: [], ...overrides,
});

function show(issues: Issue[], allSettled = false, extra: Record<string, unknown> = {}) {
  const onClose = vi.fn();
  const api = stubApi({
    [`GET ${P}/events/e1/issues/`]: { issues, all_settled: allSettled },
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    ...extra,
  });
  renderInProject(<Issues eventId="e1" eventOpen onClose={onClose} />);
  return { api, onClose };
}

test("the next step and progress line show, and awareness is confirmed in one click", async () => {
  const { api } = show([issue({})], false, { [`POST ${P}/issues/i1/aware/`]: issue({ aware_confirmed: true }) });
  expect(await screen.findByText("Send the notice.")).toBeInTheDocument();
  expect(screen.getByRole("list", { name: "Notice and claim progress" }).querySelector("[aria-current=step]")).toHaveTextContent("notice");
  expect(screen.getByText(/Became aware on 09 Dec 2026, the date of the first record\?/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Yes" }));
  expect(api.sent(`POST ${P}/issues/i1/aware/`)).toEqual([{ on_date: "2026-12-09" }]);
});

test("after the notice is sent it asks about claiming", async () => {
  const { api } = show([issue({ stage: "want_claim", steps: steps("want_claim"), next_step: "Do you want to claim?" })], false, {
    [`POST ${P}/issues/i1/claim/`]: issue({}),
  });
  await userEvent.click(await screen.findByRole("button", { name: "No claim needed" }));
  expect(api.sent(`POST ${P}/issues/i1/claim/`)).toEqual([{ wants_claim: false }]);
});

test("a settled issue says who settled it and can be reopened", async () => {
  const { api } = show([issue({ stage: "settled", steps: steps("settled"), next_step: "Settled: No claim needed.", outcome: "no_claim_needed", settled_by: "ruby", settled_on: "2026-12-20" })], true, {
    [`POST ${P}/issues/i1/reopen/`]: issue({}),
  });
  expect(await screen.findByText("By ruby on 20 Dec 2026.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Reopen" }));
  expect(api.sent(`POST ${P}/issues/i1/reopen/`)).toHaveLength(1);
});

test("once every issue is settled it asks to close the event", async () => {
  const { onClose } = show([issue({ stage: "settled", steps: steps("settled"), outcome: "claim_agreed" })], true);
  await userEvent.click(await screen.findByRole("button", { name: "Close event" }));
  expect(onClose).toHaveBeenCalled();
});
