import { screen, waitFor, within } from "@testing-library/react";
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
const open = () => renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");

/** Mark a fact rejected, as the server would: its sentences grey out and a redraft becomes possible. */
function withRejected(draft: Draft, key: string): Draft {
  const sections = draft.version!.sections.map((s) => ({ ...s, sentences: s.sentences.map((x) => ({ ...x, rejected: x.facts.includes(key) })) }));
  return { ...draft, version: { ...draft.version!, sections }, facts: { ...draft.facts, [key]: { ...draft.facts[key]!, rejected: true } }, can_redraft: true };
}

test("the draft links every fact to its source and marks unsourced text, with no internal label", async () => {
  stubApi({ [`GET ${URL}`]: sampleDraft() });
  open();
  expect(await screen.findByRole("heading", { name: "Claim: TC-1 breakdown" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Fact F1" })).toHaveAttribute("href", "#fact-F1");
  const facts = screen.getByRole("list", { name: "Facts" });
  expect(within(facts).getByRole("link", { name: "TC-1 gearbox" })).toHaveAttribute("href", "/events/e1?item=i1");
  const standby = screen.getByText("Two crews on standby").closest("li")!;
  expect(within(standby).queryByText("Internal")).not.toBeInTheDocument();  // Worked out quietly, never shown.
  expect(screen.getByText("The crane was struck by lightning.").closest(".sentence")).toHaveClass("sentence-unsourced");
  expect(screen.getByText("(Unsourced: from your comments)")).toBeInTheDocument();
  // No way to type into the AI's text.
  expect(within(screen.getByRole("article", { name: "Draft" })).queryByRole("textbox")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Redraft" })).toBeDisabled();
});

test("rejecting a fact greys its sentences, enables Redraft, and can be undone", async () => {
  let draft = sampleDraft();
  const api = stubApi({
    [`GET ${URL}`]: () => draft,
    [`POST ${URL}facts/F2/`]: (body: { rejected: boolean }) => (draft = body.rejected ? withRejected(draft, "F2") : sampleDraft()),
  });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Reject F2: Two crews on standby" }));
  expect(api.sent(`POST ${URL}facts/F2/`)).toEqual([{ rejected: true }]);
  await waitFor(() => expect(screen.getByText("Two crews stood by for three days.").closest(".sentence")).toHaveClass("sentence-rejected"));
  expect(screen.getByRole("button", { name: "Redraft" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));  // From the toast.
  await waitFor(() => expect(screen.getByRole("button", { name: "Redraft" })).toBeDisabled());
  expect(api.sent(`POST ${URL}facts/F2/`)).toEqual([{ rejected: true }, { rejected: false }]);
});

test("comments and uploads are sent, with Keep private for uploads on an event", async () => {
  const api = stubApi({
    [`GET ${URL}`]: sampleDraft(),
    [`POST ${URL}comments/`]: sampleDraft(),
    [`POST ${URL}uploads/`]: sampleDraft(),
  });
  open();
  await userEvent.type(await screen.findByLabelText("What should change or be added?"), "Mention the hire rate.");
  await userEvent.click(screen.getByRole("button", { name: "Add comment" }));
  expect(api.sent(`POST ${URL}comments/`)).toEqual([{ text: "Mention the hire rate." }]);
  await userEvent.click(screen.getByLabelText("Keep private"));
  await userEvent.upload(screen.getByLabelText("Upload a file"), new File(["%PDF"], "Hire agreement.pdf", { type: "application/pdf" }));
  const form = api.sent(`POST ${URL}uploads/`)[0] as FormData;
  expect((form.get("file") as File).name).toBe("Hire agreement.pdf");
  expect(form.get("keep_private")).toBe("true");
});

test("a used comment can't be removed, and an unused one can", async () => {
  const api = stubApi({
    [`GET ${URL}`]: sampleDraft({ comments: [...sampleDraft().comments, { id: "c2", text: "Typo", upload_name: "", used: false }], can_redraft: true }),
    [`DELETE ${URL}comments/c2/`]: sampleDraft(),
  });
  open();
  expect(await screen.findByText("Used in the draft")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Remove: Typo" }));
  expect(api.sent(`DELETE ${URL}comments/c2/`)).toHaveLength(1);
});

test("while the AI writes, the page says so and checks back", async () => {
  let calls = 0;
  stubApi({ [`GET ${URL}`]: () => (++calls === 1 ? sampleDraft({ status: "writing", version: null, versions: [], latest: null }) : sampleDraft()) });
  open();
  expect(await screen.findByRole("status")).toHaveTextContent("usually takes under a minute");
  expect(await screen.findByText("The slewing gearbox failed on 9 December.", {}, { timeout: 4000 })).toBeInTheDocument();
});

test("earlier versions stay readable", async () => {
  stubApi({
    [`GET ${URL}`]: sampleDraft({ versions: [1, 2], latest: 2 }),
    [`GET ${URL}?version=1`]: sampleDraft({ versions: [1, 2], latest: 2, version: { ...sampleDraft().version!, number: 1, sections: [{ heading: "", sentences: [{ id: "S1", text: "The first wording.", facts: [], unsourced: true, from_comments: false, rejected: false }] }] } }),
  });
  open();
  await userEvent.selectOptions(await screen.findByLabelText("Version"), "1");
  expect(await screen.findByText("The first wording.")).toBeInTheDocument();
  expect(screen.getByText(/earlier version/)).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Comments or additions" })).not.toBeInTheDocument();
});

test("what would make this stronger lists neutral suggestions with their clause", async () => {
  let draft = sampleDraft();
  const items = [{ text: "File the crane service records.", why: "They show the cause.", clause: { chunk_id: "k1", label: "General Conditions, 20.1 Claims" } }];
  stubApi({ [`GET ${URL}`]: () => draft, [`POST ${URL}stronger/`]: () => (draft = sampleDraft({ stronger: { version: 1, items } })) });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Suggest additions" }));
  expect(await screen.findByText("File the crane service records.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "General Conditions, 20.1 Claims" })).toHaveAttribute("href", "/contract?chunk=k1");
});

test("a failed draft explains why and can be tried again", async () => {
  const api = stubApi({
    [`GET ${URL}`]: sampleDraft({ status: "failed", error: "The AI service didn't respond. Try again.", version: null, versions: [], latest: null }),
    [`POST ${URL}redraft/`]: sampleDraft({ status: "writing" }),
  });
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("didn't respond");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(api.sent(`POST ${URL}redraft/`)).toHaveLength(1);
});
