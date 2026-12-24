import { screen, within } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { sampleDraft } from "../../test/drafts";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { DraftPage } from "./DraftPage";

afterEach(() => vi.unstubAllGlobals());

const URL = "/api/projects/p1/drafts/d1/";
const open = () => renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");

test("while a redraft is written, every change is greyed out and disabled, then unlocks", async () => {
  let calls = 0;
  // The page loads mid-redraft (as after a refresh), then the server reports the new version.
  stubApi({
    [`GET ${URL}`]: () => (++calls === 1 ? sampleDraft({ status: "writing", can_redraft: false }) : sampleDraft({ versions: [1, 2], latest: 2 })),
    [`GET ${URL}history/`]: [],
  });
  open();
  expect(await screen.findByRole("status")).toHaveTextContent("changes are paused until it's done");
  const comments = screen.getByRole("region", { name: "Comments or additions" });
  expect(comments).toHaveClass("is-locked");
  expect(within(comments).getByLabelText("What should change or be added?")).toBeDisabled();
  expect(within(comments).getByRole("button", { name: "Upload a file" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Redraft" })).toBeDisabled();
  expect(screen.getByRole("button", { name: /^Reject F1/ })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Publish claim" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Suggest additions" })).toBeDisabled();
  expect(await screen.findByRole("option", { name: "Version 2 (latest)" }, { timeout: 4000 })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /^Reject F1/ })).toBeEnabled();
  expect(screen.getByLabelText("What should change or be added?")).toBeEnabled();
});

test("a stalled or failed run unlocks with its reason and the previous version", async () => {
  stubApi({
    [`GET ${URL}`]: sampleDraft({ status: "failed", error: "The AI took too long and was stopped. Your previous version and comments are kept. Try again.", can_redraft: true }),
    [`GET ${URL}history/`]: [],
  });
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("took too long");
  expect(screen.getByText("The slewing gearbox failed on 9 December.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Redraft" })).toBeEnabled();
  expect(screen.getByRole("button", { name: "Publish claim" })).toBeEnabled();
});
