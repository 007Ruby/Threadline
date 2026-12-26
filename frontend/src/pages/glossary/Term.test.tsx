import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { renderInProject } from "../../test/project";
import { Term } from "./Term";
import { TERMS, termFor, termForCard } from "./terms";

const NOTICE = { name: "What's a notice?" };

test("it says what the word means, and nothing about this contract", async () => {
  renderInProject(<Term name="notice" />);
  await userEvent.hover(screen.getByRole("button", NOTICE));
  expect(screen.getByRole("note")).toHaveTextContent(TERMS.notice.means);
  // Dates and clauses are Why?'s job, so the two can never disagree.
  expect(Object.values(TERMS).some((term) => /your contract|\d+ days/i.test(term.means))).toBe(false);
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
