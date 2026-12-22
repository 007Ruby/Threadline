import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../../test/project";
import { DownloadClaim } from "./DownloadClaim";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const BASE = "/api/projects/p1/published/pub1/download/";
const MANIFEST = { appendices: [{ letter: "A", title: "TC-1 gearbox", item_id: "i1", separate: [{ id: "x1", filename: "Rates.xlsx" }] }] };

/** Serve files as downloads named by the server, and the manifest as JSON, keeping each request and saved name. */
function serve() {
  const paths: string[] = [];
  const saved: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    paths.push(path);
    if (path === `${BASE}manifest/`) return new Response(JSON.stringify(MANIFEST));
    const name = path.includes("type=docx") ? "Claim - published version 1.docx" : path.includes("/attachments/") ? "Rates.xlsx" : "Claim - published version 1.pdf";
    return new Response("file", { headers: { "Content-Disposition": `attachment; filename="${name}"` } });
  }));
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:file", revokeObjectURL: () => undefined }));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.download);
  });
  return { paths, saved };
}

test("Download claim saves the PDF, then lists files that couldn't become pages", async () => {
  const { paths, saved } = serve();
  renderInProject(<DownloadClaim publicationId="pub1" kind="claim" />);
  await userEvent.click(screen.getByRole("button", { name: "Download claim" }));
  await vi.waitFor(() => expect(saved).toEqual(["Claim - published version 1.pdf"]));
  expect(paths[0]).toBe(`${BASE}?type=pdf`);
  await userEvent.click(await screen.findByRole("button", { name: "Rates.xlsx" }));
  await vi.waitFor(() => expect(saved).toContain("Rates.xlsx"));
  expect(paths).toContain("/api/projects/p1/items/i1/attachments/x1/");
});

test("the Word copy downloads for editing, and RFIs are named as such", async () => {
  const { paths, saved } = serve();
  renderInProject(<DownloadClaim publicationId="pub1" kind="rfi" />);
  expect(screen.getByRole("button", { name: "Download RFI" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Word copy" }));
  await vi.waitFor(() => expect(saved).toEqual(["Claim - published version 1.docx"]));
  expect(paths).toEqual([`${BASE}?type=docx`]);
});
