import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractDate, Issue } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { Issues } from "./Issues";
import { WarningNotices } from "./WarningNotices";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const date = (rule: string, overrides: Partial<ContractDate>): ContractDate => ({
  rule, label: rule, status: "confirmed", state: "period", period_days: 21, day_basis: "calendar", counted_from: "notice_sent",
  counted_from_label: "sending the notice", clause: { chunk_id: "c1", label: "16.1", quote: "21 days" }, confirmed_by: "ruby",
  confirmed_at: null, entered_by_hand: false, asked_by: null, asked_at: null, suggested: null, ...overrides,
});

test("the ? says what the contract allows, or that it has no such clause", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [date("suspension_notice", {}), date("termination_notice", { state: "not_found", period_days: null })], can_edit: true } });
  renderInProject(<WarningNotices eventFor={async () => "e1"} />);
  await userEvent.click(await screen.findByRole("button", { name: "What the contract says about a notice of suspension" }));
  expect(screen.getByRole("tooltip")).toHaveTextContent("Your contract (16.1) needs notice first: 21 days from sending the notice.");
  await userEvent.click(screen.getByRole("button", { name: "What the contract says about a notice of suspension" }));
  await userEvent.click(screen.getByRole("button", { name: "What the contract says about a notice of termination" }));
  expect(screen.getByRole("tooltip")).toHaveTextContent("Threadline found no clause for this in your contract.");
});

test("you pick the reason, and the draft starts with it", async () => {
  const api = stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`POST ${P}/events/e1/drafts/`]: { id: "d1", kind: "suspension" },
    [`GET ${P}/drafts/d1/`]: { id: "d1", kind: "suspension", status: "writing" },
  });
  renderInProject(<WarningNotices eventFor={async () => "e1"} />);
  await userEvent.click(screen.getByRole("button", { name: "Notice of suspension" }));
  expect(screen.getByText("This can have serious consequences. Get legal advice before sending.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "The Employer hasn't paid an amount certified on time" }));
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "suspension", reason: "late_payment" }]);
});

const warning = (stage: string, next: string): Issue => ({
  id: "w1", kind: "termination", kind_label: "Notice of termination", stage, next_step: next,
  steps: ["write", "countdown", "check", "settled"].map((key) => ({ key, label: key, done: false, current: key === stage })),
  aware_on: null, aware_confirmed: false, wants_claim: null, rejection_disputed: false, outcome: null, outcome_label: null,
  settled_by: null, settled_on: null, rule_needed: null, due: [], countdown_ends: "2026-12-16",
});

test("at the end of the countdown it asks whether it was fixed", async () => {
  const api = stubApi({
    [`GET ${P}/events/e1/issues/`]: { issues: [warning("check", "The notice period has ended. Has this been fixed?")], all_settled: false },
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`POST ${P}/issues/w1/not-fixed/`]: warning("ended", "The notice period has ended. Get legal advice before going further."),
  });
  renderInProject(<Issues eventId="e1" eventOpen onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: "No, it isn't fixed" }));
  expect(api.sent(`POST ${P}/issues/w1/not-fixed/`)).toHaveLength(1);
});

test("the ended message advises legal advice and never says terminate", async () => {
  stubApi({
    [`GET ${P}/events/e1/issues/`]: { issues: [warning("ended", "The notice period has ended. Get legal advice before going further.")], all_settled: false },
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
  });
  renderInProject(<Issues eventId="e1" eventOpen onClose={() => {}} />);
  expect(await screen.findByText("The notice period has ended. Get legal advice before going further.")).toBeInTheDocument();
  expect(document.body.textContent?.toLowerCase()).not.toContain("you can terminate");
});
