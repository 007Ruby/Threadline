import { fireEvent, screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { sampleDraft } from "../../test/drafts";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { DraftPage } from "./DraftPage";
import { PHRASES } from "./threadWords";

afterEach(() => vi.unstubAllGlobals());

const open = (draft: object) => {
  stubApi({ "GET /api/projects/p1/drafts/d1/": draft, "GET /api/projects/p1/drafts/d1/history/": [] });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");
};
const first = () => sampleDraft({ status: "writing", version: null, versions: [], latest: null, title: "" });

test("a first draft has the page to itself, and says you can leave", async () => {
  open(first());
  expect(await screen.findByRole("heading", { name: "Writing your claim" })).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("You can leave this page");
  expect(screen.queryByText("Facts used")).not.toBeInTheDocument();
});

test("the thread writes each phrase in turn, then starts again", async () => {
  open(first());
  await screen.findByRole("heading", { name: "Writing your claim" });
  const seen = [];
  for (let turn = 0; turn <= PHRASES.length; turn += 1) {
    seen.push(document.querySelector(".thread-words p")!.textContent);
    // jsdom has no animations, so React listens for the older name there.
    fireEvent(document.querySelector(".thread-words svg")!, new Event("webkitAnimationIteration", { bubbles: true }));
  }
  expect(seen).toEqual(["Cultivating facts", "Running through timelines", "Checking the contract", "Cultivating facts"]);
});

test("a redraft keeps your last version on the page", async () => {
  open(sampleDraft({ status: "writing" }));
  expect(await screen.findByRole("heading", { name: "Rewriting your claim" })).toBeInTheDocument();
  expect(screen.getByText("The slewing gearbox failed on 9 December.")).toBeInTheDocument();
});
