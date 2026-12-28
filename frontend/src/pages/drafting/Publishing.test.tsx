import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Draft, Publication, PublishWarnings } from "../../api/types";
import { sampleDraft } from "../../test/drafts";
import { renderInProject } from "../../test/project";
import { reply, stubApi } from "../../test/stubApi";
import { DraftPage } from "./DraftPage";
import { PublishWarning } from "./PublishWarning";
import { PublishedPage } from "./PublishedPage";

afterEach(() => vi.unstubAllGlobals());

const P = "/api/projects/p1";
const WARNINGS: PublishWarnings = {
  private_wording: [{ wording: "our internal estimate puts the crane repair at AED 95,000", sentence: "S2", item_id: "n1", item_title: "Cost note" }],
  unshared: [{ item_id: "i2", item_title: "TC-1 standby", can_share: true }],
  audience: { label: "Everyone on Marina", people: ["Noor", "Ruby"] },
};
const PUBLISHED: Publication = {
  id: "pub1", number: 1, kind: "claim", title: "Claim: TC-1 breakdown", published_at: "2026-12-18T08:00:00Z", published_by: "Ruby",
  mine: true, draft_id: "d1", event: { id: "e1", title: "Crane breakdown" }, item_id: null, sent_version: null, latest: true,
  sections: [{ heading: "Facts", sentences: [{ id: "S1", text: "The slewing gearbox failed on 9 December.", facts: ["F1"] }, { id: "S2", text: "Crews stood by.", facts: [] }] }],
  facts: { F1: { statement: "Gearbox failed", quote: "slewing gearbox failed on 9 December", source: "record", internal: false, record: { id: "i1", title: "TC-1 gearbox" } } },
};

function openDraft(routes: Record<string, unknown>) {
  const api = stubApi({ [`GET ${P}/drafts/d1/history/`]: [], ...routes });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");
  return api;
}

test("a clean draft publishes straight away and lists the published version", async () => {
  let draft: Draft = sampleDraft();
  openDraft({
    [`GET ${P}/drafts/d1/`]: () => draft,
    [`POST ${P}/drafts/d1/publish/`]: () => {
      draft = { ...draft, publications: [{ id: "pub1", number: 1, version: 1, published_at: "2026-12-18T08:00:00Z" }] };
      return PUBLISHED;
    },
  });
  await userEvent.click(await screen.findByRole("button", { name: "Publish claim" }));
  expect(await screen.findByText(/Published version 1\. Threadline never sends anything\./)).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: "Published version 1" })).toHaveAttribute("href", "/published/pub1");
  expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
});

test("warnings open a popup with the exact wording, its record and who will see it; going back is the default", async () => {
  const api = openDraft({ [`GET ${P}/drafts/d1/`]: sampleDraft(), [`POST ${P}/drafts/d1/publish/`]: reply(409, { detail: "Check what will be published.", warnings: WARNINGS }) });
  await userEvent.click(await screen.findByRole("button", { name: "Publish claim" }));
  const dialog = await screen.findByRole("alertdialog", { name: "Check before you publish" });
  expect(dialog).toHaveTextContent("“our internal estimate puts the crane repair at AED 95,000”");
  expect(within(dialog).getByRole("link", { name: "Cost note" })).toHaveAttribute("href", "/?item=n1");
  expect(dialog).toHaveTextContent("Who will see it: Everyone on Marina (Noor, Ruby).");
  expect(within(dialog).getByRole("button", { name: "Go back and edit" })).toHaveFocus();
  await userEvent.click(within(dialog).getByRole("button", { name: "Go back and edit" }));
  expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  expect(api.sent(`POST ${P}/drafts/d1/publish/`)).toEqual([{}]);
});

test("publishing anyway confirms the override and shares the records ticked", async () => {
  let calls = 0;
  const api = openDraft({
    [`GET ${P}/drafts/d1/`]: sampleDraft(),
    [`POST ${P}/drafts/d1/publish/`]: () => (++calls === 1 ? reply(409, { warnings: WARNINGS }) : PUBLISHED),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Publish claim" }));
  const dialog = await screen.findByRole("alertdialog");
  await userEvent.click(within(dialog).getByLabelText("Share “TC-1 standby” with the project"));
  await userEvent.click(within(dialog).getByRole("button", { name: "Publish anyway" }));
  expect(api.sent(`POST ${P}/drafts/d1/publish/`)).toEqual([{}, { override: true, share_items: ["i2"] }]);
  await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
});

test("Escape closes the popup without publishing", async () => {
  const api = openDraft({ [`GET ${P}/drafts/d1/`]: sampleDraft(), [`POST ${P}/drafts/d1/publish/`]: reply(409, { warnings: WARNINGS }) });
  await userEvent.click(await screen.findByRole("button", { name: "Publish claim" }));
  await screen.findByRole("alertdialog");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  expect(api.sent(`POST ${P}/drafts/d1/publish/`)).toHaveLength(1);
});

test("a response can be shared only once its email is filed and shared", async () => {
  const response = sampleDraft({ kind: "response", item: { id: "a", title: "Re: TC-1", private: false, events: [] } });
  delete response.event;
  openDraft({ [`GET ${P}/drafts/d1/`]: response });
  expect(await screen.findByRole("button", { name: "Share response" })).toBeDisabled();
  expect(screen.getByText("File the email under an event to share this response.")).toBeInTheDocument();
});

test("the history shows an override's private details to you", async () => {
  openDraft({
    [`GET ${P}/drafts/d1/`]: sampleDraft(),
    [`GET ${P}/drafts/d1/history/`]: [{
      action: "draft.published", at: "2026-12-18T08:00:00Z", by: "Ruby", changes: { publication: 1, warning_count: 2 },
      private_details: { private_wording: WARNINGS.private_wording, unshared: WARNINGS.unshared },
    }],
  });
  await userEvent.click(await screen.findByText("History"));
  expect(screen.getByText(/Published by Ruby, .* after 2 warnings/)).toBeInTheDocument();
  expect(screen.getByText(/“our internal estimate puts the crane repair at AED 95,000” from Cost note/)).toBeInTheDocument();
});

test("the published page shows the fixed text with its sources, and you can add the sent version", async () => {
  let publication = PUBLISHED;
  const api = stubApi({
    [`GET ${P}/published/pub1/`]: () => publication,
    [`POST ${P}/published/pub1/sent-version/`]: () => (publication = { ...PUBLISHED, sent_version: { id: "s1", title: "Sent version: Claim: TC-1 breakdown" } }),
  });
  renderInProject(<Routes><Route path="/published/:publicationId" element={<PublishedPage />} /></Routes>, "/published/pub1");
  expect(await screen.findByText("The slewing gearbox failed on 9 December.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "TC-1 gearbox" })).toHaveAttribute("href", "/events/e1?item=i1");
  await userEvent.upload(screen.getByLabelText("Choose the sent version"), new File(["%PDF"], "Claim signed.pdf"));
  expect((api.sent(`POST ${P}/published/pub1/sent-version/`)[0] as FormData).get("file")).toBeInstanceOf(File);
  expect(await screen.findByRole("link", { name: "Sent version: Claim: TC-1 breakdown" })).toHaveAttribute("href", "/events/e1?item=s1");
});

test("colleagues read the published page but can't add the sent version", async () => {
  stubApi({ [`GET ${P}/published/pub1/`]: { ...PUBLISHED, mine: false, draft_id: null } });
  renderInProject(<Routes><Route path="/published/:publicationId" element={<PublishedPage />} /></Routes>, "/published/pub1");
  await screen.findByText("The slewing gearbox failed on 9 December.");
  expect(screen.queryByRole("button", { name: /sent version/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Open your draft" })).not.toBeInTheDocument();
});

test("everyone sees what's published on the event", async () => {
  const { Documents } = await import("../event/EventDrafts");
  stubApi({ [`GET ${P}/events/e1/drafts/`]: [], [`GET ${P}/events/e1/published/`]: [{ ...PUBLISHED, mine: false, draft_id: null, sections: undefined, facts: undefined, sent_version: { id: "s1", title: "Sent" } }] });
  renderInProject(<Documents home="events/e1" />);
  expect(await screen.findByRole("link", { name: "Claim: TC-1 breakdown" })).toHaveAttribute("href", "/published/pub1");
  const list = screen.getByText("Drafts and published documents (1)").closest("details");
  expect(list).toHaveTextContent(/published by Ruby on .*, version 1, sent version added/);
});

test("figures with no source and risky wording are shown before publishing", () => {
  const warnings = {
    ...WARNINGS, private_wording: [], unshared: [], figures: [{ figure: "AED 48,000", sentence: "It cost AED 48,000." }],
    wording: [{ why: "It may take the blame", words: "our fault", sentence: "It was our fault." }],
  };
  render(<PublishWarning warnings={warnings} action="Publish" pending={false} onBack={() => undefined} onConfirm={() => undefined} />);
  expect(screen.getByRole("region", { name: "Figures with no source" })).toHaveTextContent("AED 48,000 in “It cost AED 48,000.”");
  expect(screen.getByRole("region", { name: "Wording to check" })).toHaveTextContent("It may take the blame: “our fault”");
});
