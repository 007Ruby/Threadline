import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { EventDetailPage } from "./EventDetailPage";

const EVENT = (binned: boolean, published = true) => ({
  id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", timeline: [],
  binned_at: binned ? "2026-12-17T00:00:00Z" : null, has_published_claim: published,
});

afterEach(() => vi.unstubAllGlobals());

/** Serve the event as JSON and the claim pack as a named zip, keeping each request. */
function serve(binned = false, published = true) {
  const calls: { path: string; init: RequestInit | undefined }[] = [];
  document.cookie = "csrftoken=token-1";
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, init });
    if (path.endsWith("/claim-pack/")) {
      return new Response("PK", { headers: { "Content-Disposition": 'attachment; filename="Claim pack - Groundwater.zip"' } });
    }
    if (path.endsWith("/drafts/")) return new Response("[]");
    return new Response(JSON.stringify(EVENT(binned, published)));
  }));
  return calls;
}

test("export claim pack posts with the CSRF token and saves the zip under the server's name", async () => {
  const calls = serve();
  const saved: string[] = [];
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:pack", revokeObjectURL: () => undefined }));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.download);
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  await userEvent.click(await screen.findByRole("button", { name: "Export claim pack" }));
  await vi.waitFor(() => expect(saved).toEqual(["Claim pack - Groundwater.zip"]));
  const post = calls.find((call) => call.path === "/api/projects/p1/events/e1/claim-pack/");
  expect(post?.init?.method).toBe("POST");
  expect(new Headers(post?.init?.headers).get("X-CSRFToken")).toBe("token-1");
  click.mockRestore();
});

test("a binned event can't be exported", async () => {
  serve(true);
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  expect(await screen.findByRole("heading", { name: "Groundwater" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Export claim pack" })).not.toBeInTheDocument();
});

test("the export waits until a claim is published", async () => {
  serve(false, false);
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  const button = await screen.findByRole("button", { name: "Export claim pack" });
  expect(button).toBeDisabled();
  expect(button).toHaveAttribute("title", "Publish a claim to this event first");
});
