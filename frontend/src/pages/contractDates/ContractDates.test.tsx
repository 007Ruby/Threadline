import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractDate } from "../../api/types";
import { renderInProject, PROJECT } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { ContractDateCheck } from "./ContractDateCheck";
import { ContractDates } from "./ContractDates";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const clause = { chunk_id: "c1", label: "Particular Conditions, 20.1", quote: "within 28 days" };
const base: ContractDate = {
  rule: "notice", label: "Notice of claim", status: "empty", state: null, period_days: null, day_basis: "calendar",
  counted_from: "aware", counted_from_label: "becoming aware", clause: null, confirmed_by: null, confirmed_at: null,
  entered_by_hand: false, asked_by: null, asked_at: null, suggested: null,
};
const suggested = {
  state: "period" as const, period_days: 28, day_basis: "calendar" as const, counted_from: "aware", counted_from_label: "becoming aware",
  reason: "", clause, question: "Your contract says notices are due within 28 days of becoming aware.",
};
const toCheck: ContractDate = { ...base, status: "to_check", suggested };
const confirmed: ContractDate = { ...base, status: "confirmed", state: "period", period_days: 28, clause, confirmed_by: "ruby" };

test("each row says its period, clause and status in words", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [toCheck, { ...base, rule: "rfi_reply", label: "Reply to an RFI", status: "confirmed", state: "not_found", confirmed_by: "ruby" }], can_edit: true } });
  renderInProject(<ContractDates />);
  expect(await screen.findByText("Threadline read: 28 days from becoming aware")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Particular Conditions, 20.1" })).toHaveAttribute("href", "/contract?chunk=c1&quote=within%2028%20days");
  expect(screen.getByText("Not found in the contract")).toBeInTheDocument();
  expect(screen.getByText("Check this")).toBeInTheDocument();
});

test("a manager's change shows which due dates move before saving", async () => {
  const api = stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [confirmed], can_edit: true },
    [`PATCH ${P}/contract-dates/notice/?preview=1`]: { moves: [{ deadline_id: "d1", event_id: "e1", event_title: "Crane breakdown", action: "Give notice", from: "2026-12-01", to: "2026-11-17" }] },
    [`PATCH ${P}/contract-dates/notice/`]: confirmed,
  });
  renderInProject(<ContractDates />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
  await userEvent.clear(screen.getByLabelText("Days"));
  await userEvent.type(screen.getByLabelText("Days"), "14");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText(/Crane breakdown, Give notice/)).toBeInTheDocument();
  expect(api.sent(`PATCH ${P}/contract-dates/notice/`)).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "Save and move these dates" }));
  expect(api.sent(`PATCH ${P}/contract-dates/notice/`)).toEqual([{ state: "period", period_days: 14, day_basis: "calendar", counted_from: "aware" }]);
});

test("others can agree but not edit, and can ask a manager", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [confirmed], can_edit: false }, [`POST ${P}/contract-dates/notice/ask/`]: confirmed });
  renderInProject(<ContractDates />, "/", { ...PROJECT, can_manage: false, my_role: "member" });
  await userEvent.click(await screen.findByRole("button", { name: "Ask a manager" }));
  expect(api.sent(`POST ${P}/contract-dates/notice/ask/`)).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
});

test("the small box asks once and saves the answer", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [toCheck], can_edit: false }, [`POST ${P}/contract-dates/notice/agree/`]: confirmed });
  renderInProject(<ContractDateCheck rule="notice" />);
  expect(await screen.findByText(/Your contract says notices are due within 28 days of becoming aware. Right\?/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Yes" }));
  expect(api.sent(`POST ${P}/contract-dates/notice/agree/`)).toHaveLength(1);
});

test("the small box stays away once a rule is confirmed", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [confirmed], can_edit: true } });
  const { container } = renderInProject(<ContractDateCheck rule="notice" />);
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(container.textContent).toBe("");
});
