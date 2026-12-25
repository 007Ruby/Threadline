import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";

afterEach(() => vi.unstubAllGlobals());

function stubMe(status: number) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status })));
}

test("a signed-out visitor sees the landing page", async () => {
  stubMe(401);
  renderApp(<App />, "/");
  expect(await screen.findByRole("heading", { name: /^Every event\s*leaves a trail/ })).toBeInTheDocument();
});

test.each(["/inbox", "/events/e1", "/?item=i1"])("a signed-out visitor to %s is sent to sign-in", async (route) => {
  stubMe(401);
  renderApp(<App />, route);
  expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
});

test("a signed-in user stays in the app", async () => {
  stubApi({
    "GET /api/auth/me/": { id: "1", username: "a", email: "", display_name: "A", role: "admin", company_name: "Co" },
    "GET /api/projects/": [],
  });
  renderApp(<App />, "/");
  expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
});

test("a server failure shows an error instead of sign-in", async () => {
  stubMe(500);
  renderApp(<App />, "/");
  expect(await screen.findByText(/could not be reached/)).toBeInTheDocument();
});
