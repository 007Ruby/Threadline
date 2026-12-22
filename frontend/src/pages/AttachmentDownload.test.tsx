import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { InboxPage } from "./InboxPage";

const ITEM: Item = {
  id: "a", type: "email", title: "EI-047", body: "See attached.", occurred_on: "2026-12-10", added_at: "", event_id: null, event_title: null,
  tab: "action", suggestion: null,
  email: { direction: "received", from: "Layla <l@engineer.example>", to: ["us@buildco.example"], cc: [], attachments: ["EI-047.pdf"] },
  files: [{ id: "f1", filename: "EI-047.pdf", size: 48_200, text_source: "text", text: "", truncated: false }],
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** Serve the inbox as JSON and the file as a download, keeping each request. */
function serve(fileStatus = 200) {
  const calls: { path: string; init: RequestInit | undefined }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, init });
    if (path.includes("/attachments/")) {
      return fileStatus === 200
        ? new Response("PDF", { headers: { "Content-Disposition": 'attachment; filename="EI-047.pdf"' } })
        : new Response("{}", { status: fileStatus });
    }
    if (path.endsWith("/items/")) return new Response(JSON.stringify([ITEM]));
    if (path.endsWith("/brief/")) return new Response(JSON.stringify({ new_today: 0, decisions_needed: 1, due_soon: 0 }));
    return new Response("[]");
  }));
  return calls;
}

test("an attachment is fetched with the login cookie and saved under its name, so it works on the hosted site", async () => {
  const calls = serve();
  const saved: string[] = [];
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:file", revokeObjectURL: () => undefined }));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.download);
  });
  renderInProject(<InboxPage />, "/?item=a");
  await userEvent.click(await screen.findByRole("button", { name: /EI-047.pdf 48 KB/ }));
  await vi.waitFor(() => expect(saved).toEqual(["EI-047.pdf"]));
  const download = calls.find((call) => call.path.endsWith("/api/projects/p1/items/a/attachments/f1/"));
  expect(download?.init?.method).toBe("GET");
  expect(download?.init?.credentials).toBe("include");
});

test("a failed download says so", async () => {
  serve(404);
  renderInProject(<InboxPage />, "/?item=a");
  await userEvent.click(await screen.findByRole("button", { name: /EI-047.pdf 48 KB/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("EI-047.pdf couldn't be downloaded.");
});
