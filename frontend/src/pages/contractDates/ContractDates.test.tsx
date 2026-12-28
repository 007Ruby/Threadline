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
  reason: "Clause 20.1 sets the time for notices.", clause, question: "Your contract says notices are due within 28 days of becoming aware.",
};
const toCheck: ContractDate = { ...base, status: "to_check", suggested };
const confirmed: ContractDate = { ...base, status: "confirmed", state: "period", period_days: 28, clause, confirmed_by: "ruby" };

test("each row says its period, clause and status in words", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [toCheck, { ...base, rule: "rfi_reply", label: "Reply to an RFI", status: "confirmed", state: "not_found", confirmed_by: "ruby" }], can_edit: true } });
  renderInProject(<ContractDates />);
  expect(await screen.findByText("28 days from becoming aware")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Particular Conditions, 20.1" })).toHaveAttribute("href", "/contract?chunk=c1&quote=within%2028%20days");
  expect(screen.getByText("Not found in the contract")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "1 date to check" })).toBeInTheDocument();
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

const reading = { state: "done" as const, read_at: "2026-12-26T01:00:00Z", found: 2, has_contract: true };

test("a suggested date says why, in the contract's words, and one click accepts it", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [toCheck], can_edit: true, reading }, [`POST ${P}/contract-dates/notice/agree/`]: confirmed });
  renderInProject(<ContractDates />);
  expect(await screen.findByText(/Clause 20.1 sets the time for notices. “within 28 days”/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Accept" }));
  expect(api.sent(`POST ${P}/contract-dates/notice/agree/`)).toHaveLength(1);
});

test("several suggested dates can be accepted together", async () => {
  const api = stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [toCheck, { ...toCheck, rule: "detailed_claim", label: "Detailed claim" }], can_edit: true, reading },
    [`POST ${P}/contract-dates/agree-all/`]: { dates: [], can_edit: true },
  });
  renderInProject(<ContractDates />);
  await userEvent.click(await screen.findByRole("button", { name: "Accept all 2" }));
  expect(api.sent(`POST ${P}/contract-dates/agree-all/`)).toHaveLength(1);
});

test("a manager can read the contract again", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [confirmed], can_edit: true, reading }, [`POST ${P}/contract-dates/check/`]: reading });
  renderInProject(<ContractDates />);
  expect(await screen.findByText("Last read on 26 Dec 2026.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Read the contract again" }));
  expect(api.sent(`POST ${P}/contract-dates/check/`)).toHaveLength(1);
});

test("it says when the contract is being read, and when the AI isn't set up", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true, reading: { ...reading, state: "reading" } } });
  const first = renderInProject(<ContractDates />);
  expect(await screen.findByRole("button", { name: "Reading…" })).toBeDisabled();
  first.unmount();
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true, reading: { ...reading, state: "not_set_up" } } });
  renderInProject(<ContractDates />);
  expect(await screen.findByText("The AI isn't set up on this server, so dates need entering by hand.")).toBeInTheDocument();
});

test("where the contract is silent, a manager can add a target of their own", async () => {
  const silent: ContractDate = { ...base, rule: "rfi_reply", label: "Reply to an RFI", status: "confirmed", state: "not_found", confirmed_by: "ruby", can_target: true, target: null };
  const api = stubApi({
    [`GET ${P}/contract-dates/`]: { dates: [silent], can_edit: true }, [`PATCH ${P}/contract-dates/rfi_reply/?preview=1`]: { moves: [] }, [`PATCH ${P}/contract-dates/rfi_reply/`]: silent,
  });
  renderInProject(<ContractDates />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
  expect(screen.getByText(/A target is only your own reminder/)).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Your own target, in days (optional)"), "14");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`PATCH ${P}/contract-dates/rfi_reply/`)[0]).toMatchObject({ state: "not_found", period_days: 14 });
});

test("a target is never shown as the contract's", async () => {
  stubApi({ [`GET ${P}/contract-dates/`]: { dates: [{ ...confirmed, state: "no_fixed_period", target: { days: 7, basis: "calendar", by: "Ruby" } }], can_edit: true } });
  renderInProject(<ContractDates />);
  expect(await screen.findByText("No fixed period")).toBeInTheDocument();
  expect(screen.getByText("Your own target: 7 days from becoming aware, set by Ruby.")).toBeInTheDocument();
});

test("one to check shows the clauses, and a person picks", async () => {
  const check = { why: "The AI didn't find this, but these clauses look close.", clauses: [{ ...clause, quote: "send its tax invoice within 5 days", days: 5, basis: "calendar" }] };
  const unclear: ContractDate = { ...toCheck, rule: "tax_invoice", label: "Tax invoice", suggested: { ...suggested, state: "not_found", period_days: null, clause: null, question: null, check } };
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [unclear, toCheck], can_edit: true, reading }, [`POST ${P}/contract-dates/tax_invoice/agree/`]: confirmed });
  renderInProject(<ContractDates />);
  const box = await screen.findByRole("group", { name: "Check Tax invoice" });
  expect(box).toHaveTextContent("The AI didn't find this, but these clauses look close.");
  expect(screen.queryByRole("button", { name: /Accept all/ })).not.toBeInTheDocument(); // Only one is clear enough to accept.
  await userEvent.click(screen.getByRole("button", { name: "Use 5 days" }));
  expect(api.sent(`POST ${P}/contract-dates/tax_invoice/agree/`)).toEqual([{ chunk_id: "c1" }]);
});
