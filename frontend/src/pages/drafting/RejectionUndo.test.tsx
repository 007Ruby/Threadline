import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Draft } from "../../api/types";
import { sampleDraft } from "../../test/drafts";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { DraftPage } from "./DraftPage";

afterEach(() => vi.unstubAllGlobals());

const URL = "/api/projects/p1/drafts/d1/";

/** Version 2, after F2 was rejected and its sentence redrafted away. */
function redrafted(rejected: boolean): Draft {
  const base = sampleDraft({ versions: [1, 2], latest: 2, can_redraft: !rejected });
  const sections = base.version!.sections.map((s) => ({ ...s, sentences: s.sentences.filter((x) => !x.facts.includes("F2")) }));
  return { ...base, version: { ...base.version!, number: 2, sections }, facts: { ...base.facts, F2: { ...base.facts.F2!, rejected } } };
}

test("a fact rejected in an earlier version stays listed, crossed out, and can be restored", async () => {
  let draft = redrafted(true);
  const api = stubApi({
    [`GET ${URL}`]: () => draft,
    [`GET ${URL}history/`]: [],
    [`POST ${URL}facts/F2/`]: (body: { rejected: boolean }) => (draft = redrafted(body.rejected)),
  });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");
  const facts = await screen.findByRole("list", { name: "Facts" });
  const item = within(facts).getByText("Two crews on standby").closest("li")!;
  expect(item).toHaveClass("fact-rejected");
  expect(item).toHaveTextContent("Undo to let the next redraft use it again.");
  expect(screen.getByRole("button", { name: "Redraft" })).toBeDisabled();
  await userEvent.click(within(item).getByRole("button", { name: /Undo rejecting F2/ }));
  expect(api.sent(`POST ${URL}facts/F2/`)).toEqual([{ rejected: false }]);
  expect(await screen.findByRole("button", { name: "Redraft" })).toBeEnabled();
});

test("a restored fact stays listed until the redraft, so it can be rejected again", async () => {
  const base = redrafted(false);
  const draft = { ...base, version: { ...base.version!, rejected_facts: ["F2"] } };
  stubApi({ [`GET ${URL}`]: draft, [`GET ${URL}history/`]: [] });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");
  const item = (await screen.findByText("Two crews on standby")).closest("li")!;
  expect(item).toHaveTextContent("Restored. Redraft to use it again.");
  expect(within(item).getByRole("button", { name: /^Reject F2/ })).toBeEnabled();
});
