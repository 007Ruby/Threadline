import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractDate } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { Term } from "./Term";
import { TERMS, termFor, termForCard } from "./terms";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const notice = (overrides: Partial<ContractDate> = {}): ContractDate => ({
  rule: "notice", label: "Notice of claim", status: "confirmed", state: "period", period_days: 28, day_basis: "calendar", counted_from: "aware",
  counted_from_label: "becoming aware", clause: { chunk_id: "c1", label: "20.1", quote: "28 days" }, confirmed_by: "ruby", confirmed_at: null,
  entered_by_hand: false, asked_by: null, asked_at: null, suggested: null, ...overrides,
});

test("it says what the word means, then what this contract says, with the clause", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [notice()], can_edit: true } });
  renderInProject(<Term name="notice" />);
  expect(api.sent(`GET ${P}/contract-dates/`)).toHaveLength(0); // Nothing is loaded until it's opened.
  await userEvent.hover(screen.getByRole("button", { name: "What's a notice?" }));
  await waitFor(() => expect(screen.getByRole("note")).toHaveTextContent("doesn't commit you to claiming. In your contract: 28 days from becoming aware. See the clause"));
  expect(screen.getByRole("link", { name: "See the clause" })).toHaveAttribute("href", "/contract?chunk=c1&quote=28%20days");
});

test("a date nobody has accepted isn't presented as the contract's", async () => {
  const api = stubApi({ [`GET ${P}/contract-dates/`]: { dates: [notice({ status: "to_check" })], can_edit: true } });
  renderInProject(<Term name="notice" />);
  await userEvent.hover(screen.getByRole("button", { name: "What's a notice?" }));
  await waitFor(() => expect(api.sent(`GET ${P}/contract-dates/`)).toHaveLength(1));
  expect(screen.getByRole("note")).not.toHaveTextContent("In your contract");
});

test("each step and suggestion explains its own word", () => {
  expect(termFor({ kind: "write", document: "claim" })).toBe("claim");
  expect(termFor({ kind: "write", document: "claim", can_end_effects: true })).toBe("interim_claim");
  expect(termFor({ kind: "write", document: "claim", subject: "Final claim" })).toBe("final_claim");
  expect(termFor({ kind: "ipc" })).toBe("ipc");
  expect(termFor({ kind: "close" })).toBeUndefined();
  expect(termForCard({ type: "mark_sent", document: "notice" })).toBe("notice");
  expect(Object.values(TERMS).every((term) => term.means.length < 200)).toBe(true); // Short enough to read at a glance.
});
