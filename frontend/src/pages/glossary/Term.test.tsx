import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { renderInProject } from "../../test/project";
import { Term } from "./Term";
import { ExplainOnce } from "./TermsOnPage";
import { TERMS, TERM_FOR_RULE, termFor, termForCard, termForRow } from "./terms";

const NOTICE = { name: "What's a notice?" };

test("it says what the word means, and nothing about this contract", async () => {
  renderInProject(<Term name="notice" />);
  await userEvent.hover(screen.getByRole("button", NOTICE));
  expect(screen.getByRole("note")).toHaveTextContent(TERMS.notice.means);
  // Dates and clauses are Why?'s job, so the two can never disagree.
  expect(Object.values(TERMS).some((term) => /your contract|\d+ days/i.test(term.means))).toBe(false);
});

test("a word is explained once on a page, where it first appears", async () => {
  const page = (first: boolean) => (
    <ExplainOnce>
      {first && <p data-testid="top">Notice<Term name="notice" /></p>}
      <p data-testid="middle">Notice<Term name="notice" /> and claim<Term name="claim" /></p>
      <p data-testid="end">Notice<Term name="notice" /></p>
    </ExplainOnce>
  );
  const { rerender } = renderInProject(page(false));
  const where = () => screen.getAllByRole("button", NOTICE).map((button) => button.closest("p")!.dataset.testid);
  expect(where()).toEqual(["middle"]);
  expect(screen.getAllByRole("button", { name: "What's a claim?" })).toHaveLength(1);
  rerender(page(true)); // Something loads above it.
  expect(where()).toEqual(["top"]);
  rerender(page(false));
  expect(where()).toEqual(["middle"]);
});

test("a row on Today or Payments explains the same word as the page it opens", () => {
  expect(termForRow({ kind: "ipc" })).toBe("ipc");
  expect(termForRow({ kind: "write", document: "claim", subject: "Final claim" })).toBe("final_claim");
  expect(termForRow({ kind: "card", card_type: "notice_needed" })).toBe("notice");
  expect(termForRow({})).toBeUndefined();
  expect(TERM_FOR_RULE.termination_notice).toBe("termination");
});

test("each step and suggestion explains its own word", () => {
  expect(termFor({ kind: "write", document: "claim" })).toBe("claim");
  expect(termFor({ kind: "write", document: "claim", can_end_effects: true })).toBe("interim_claim");
  expect(termFor({ kind: "write", document: "claim", subject: "Final claim" })).toBe("final_claim");
  expect(termFor({ kind: "ipc" })).toBe("ipc");
  expect(termFor({ kind: "close" })).toBeUndefined();
  expect(termForCard({ type: "mark_sent", document: "notice" })).toBe("notice");
  expect(Object.values(TERMS).every((term) => term.means.length < 230)).toBe(true); // Short enough to read at a glance.
});
