import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractDate } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { WriteButtons } from "../event/EventDrafts";
import { WarningNotices } from "./WarningNotices";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const date = (rule: string, overrides: Partial<ContractDate>): ContractDate => ({
  rule, label: rule, status: "confirmed", state: "period", period_days: 21, day_basis: "calendar", counted_from: "notice_sent",
  counted_from_label: "sending the notice", clause: { chunk_id: "c1", label: "16.1", quote: "21 days" }, confirmed_by: "ruby",
  confirmed_at: null, entered_by_hand: false, asked_by: null, asked_at: null, suggested: null, ...overrides,
});

test("picking one shows what this contract allows, or that it has no such clause, always with a link", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [date("suspension_notice", {}), date("termination_notice", { state: "not_found", period_days: null, clause: null })], can_edit: true } });
  renderInProject(<WarningNotices paymentId="o1" />);
  await userEvent.click(screen.getByRole("button", { name: "Notice of suspension" }));
  expect(await screen.findByText(/Your contract asks for 21 days' notice before you suspend work when you haven't been paid on time/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open 16.1" })).toHaveAttribute("href", "/contract?chunk=c1&quote=21%20days");
  await userEvent.click(screen.getByRole("button", { name: "Notice of termination" }));
  expect(screen.getByText(/No clause for this was found in your contract/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open Contract dates" })).toBeInTheDocument();
});

test("the ? only says what the notice is", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [date("suspension_notice", {})], can_edit: true } });
  renderInProject(<WarningNotices paymentId="o1" />);
  await userEvent.hover(screen.getByRole("button", { name: "What's a notice of suspension?" }));
  expect(screen.getByRole("note")).toHaveTextContent("A warning that you'll stop or slow the work");
  expect(screen.getByRole("note")).not.toHaveTextContent("21");
});

test("you pick the reason, and the draft starts with it", async () => {
  const api = stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    [`POST ${P}/payments/o1/drafts/`]: { id: "d1", kind: "suspension" },
    [`GET ${P}/drafts/d1/`]: { id: "d1", kind: "suspension", status: "writing" },
  });
  renderInProject(<WarningNotices paymentId="o1" />);
  await userEvent.click(screen.getByRole("button", { name: "Notice of suspension" }));
  expect(screen.getByText("This can have serious consequences. Get legal advice before sending.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "The Employer hasn't paid an amount certified on time" }));
  expect(api.sent(`POST ${P}/payments/o1/drafts/`)).toEqual([{ kind: "suspension", reason: "late_payment" }]);
});

test("termination is only offered for not being paid", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true } });
  renderInProject(<WarningNotices paymentId="o1" />);
  await userEvent.click(screen.getByRole("button", { name: "Notice of termination" }));
  const reasons = screen.getByRole("group", { name: "Why are you giving this notice?" });
  expect(within(reasons).getAllByRole("button").map((button) => button.textContent)).toEqual(["The Employer still hasn't paid an amount certified"]);
});

test("an event offers neither notice", () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true } });
  renderInProject(<WriteButtons home="events/e1" />);
  expect(screen.queryByText(/suspension|termination/i)).not.toBeInTheDocument();
});
