import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { InternalApproval } from "../../api/types";
import { renderInProject } from "../../test/project";
import { sampleDraft } from "../../test/drafts";
import { reply, stubApi } from "../../test/stubApi";
import { DraftPage } from "./DraftPage";
import { DownloadClaim } from "./DownloadClaim";

const DRAFT = "/api/projects/p1/drafts/d1/";
const QUESTION = "These facts come from internal emails or notes. Do you approve using them here?";
const APPROVAL: InternalApproval = {
  version: 1, needed: true, approved: false,
  facts: [{ key: "F2", statement: "Two crews on standby", quote: "Two lifting crews were on standby for 3 days", record: "TC-1 standby" }],
  files: [{ id: "x1", filename: "Standby crews.jpg", record: "TC-1 standby" }],
  appendix_files: [],
};
let clipboard: ReturnType<typeof vi.fn>;

beforeEach(() => {
  clipboard = vi.fn(async () => undefined);
  Object.defineProperty(navigator, "clipboard", { value: { writeText: clipboard }, configurable: true });
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function openDraft(routes: Record<string, unknown>) {
  const api = stubApi({ [`GET ${DRAFT}`]: sampleDraft(), [`GET ${DRAFT}history/`]: [], ...routes });
  renderInProject(<Routes><Route path="/drafts/:draftId" element={<DraftPage />} /></Routes>, "/drafts/d1");
  return api;
}

test("copying asks to approve internal facts, then copies", async () => {
  let approved = false;
  const api = openDraft({
    [`GET ${DRAFT}copy/`]: () => (approved ? { text: "Facts\nThe slewing gearbox failed." } : reply(409, { detail: QUESTION, approval: APPROVAL })),
    [`POST ${DRAFT}approval/`]: () => ((approved = true), { ...APPROVAL, approved: true, rejected: [] }),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Copy text" }));
  const dialog = await screen.findByRole("dialog", { name: QUESTION });
  expect(within(dialog).getByLabelText(/Two crews on standby/)).toBeChecked();
  expect(within(dialog).queryByText("Standby crews.jpg")).not.toBeInTheDocument();  // Files only matter for downloads.
  expect(dialog).toHaveTextContent("Approved facts appear without a citation");
  await userEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
  expect(api.sent(`POST ${DRAFT}approval/`)).toEqual([{ facts: ["F2"], files: [] }]);
  await vi.waitFor(() => expect(clipboard).toHaveBeenCalledWith("Facts\nThe slewing gearbox failed."));
});

test("unticking a fact rejects it instead, and nothing is copied", async () => {
  const api = openDraft({
    [`GET ${DRAFT}copy/`]: reply(409, { detail: QUESTION, approval: APPROVAL }),
    [`POST ${DRAFT}approval/`]: { ...APPROVAL, rejected: ["F2"] },
  });
  await userEvent.click(await screen.findByRole("button", { name: "Copy text" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByLabelText(/Two crews on standby/));
  expect(dialog).toHaveTextContent("Unticked facts will be rejected");
  await userEvent.click(within(dialog).getByRole("button", { name: "Reject 1 and close" }));
  expect(api.sent(`POST ${DRAFT}approval/`)).toEqual([{ facts: [], files: [] }]);
  expect(await screen.findByText("Rejected 1 fact. Redraft before you download or copy.")).toBeInTheDocument();
  expect(clipboard).not.toHaveBeenCalled();
});

test("downloading a claim offers files on internal records as appendices", async () => {
  let approved = false;
  const saved: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    if (path.includes("/csrf/")) return new Response("{}");
    if (path.endsWith("/approval/")) {
      approved = true;
      return new Response(JSON.stringify({ ...APPROVAL, approved: true, rejected: [], sent: init?.body }));
    }
    if (path.includes("manifest")) return new Response(JSON.stringify({ appendices: [] }));
    if (!approved) return new Response(JSON.stringify({ detail: QUESTION, approval: APPROVAL }), { status: 409 });
    return new Response("pdf", { headers: { "Content-Disposition": 'attachment; filename="Claim.pdf"' } });
  }));
  vi.stubGlobal("URL", Object.assign(globalThis.URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { saved.push(this.download); });
  renderInProject(<DownloadClaim publicationId="pub1" kind="claim" />);
  await userEvent.click(screen.getByRole("button", { name: "Download claim" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByLabelText(/Standby crews.jpg/));
  await userEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
  await vi.waitFor(() => expect(saved).toEqual(["Claim.pdf"]));
  const sent = (vi.mocked(fetch).mock.calls.find(([path]) => String(path).endsWith("/approval/"))![1]!.body) as string;
  expect(JSON.parse(sent)).toEqual({ facts: ["F2"], files: ["x1"] });
});
