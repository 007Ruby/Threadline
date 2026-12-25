import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { SignInPage } from "./SignInPage";
import { LandingPage } from "./landing/LandingPage";

const USER = { id: "1", username: "ruby", email: "", display_name: "", role: "admin", company_name: "BuildCo" };

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

function renderAuth(route: string) {
  renderApp(
    <Routes>
      <Route path="/sign-in" element={<SignInPage />} />
      <Route path="/sign-up" element={<LandingPage atSignUp />} />
      <Route path="/" element={<p>Signed in home</p>} />
    </Routes>,
    route,
  );
}

/** The header has a Sign up button too, so look inside the form. */
const form = () => within(screen.getByRole("form", { name: "Sign up" }));

test("signing in sends the details and opens the app", async () => {
  const api = stubApi({ "GET /api/auth/csrf/": undefined, "POST /api/auth/login/": USER });
  renderAuth("/sign-in");
  await userEvent.type(screen.getByLabelText("Username"), "ruby");
  await userEvent.type(screen.getByLabelText("Password"), "harbour-crane-delay");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(api.sent("POST /api/auth/login/")).toEqual([{ username: "ruby", password: "harbour-crane-delay" }]);
  expect(await screen.findByText("Signed in home")).toBeInTheDocument();
});

test("a signed-out browser fetches a CSRF cookie before signing in", async () => {
  const api = stubApi({ "GET /api/auth/csrf/": undefined, "POST /api/auth/login/": USER });
  renderAuth("/sign-in");
  await userEvent.type(screen.getByLabelText("Username"), "ruby");
  await userEvent.type(screen.getByLabelText("Password"), "x");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(api.sent("GET /api/auth/csrf/")).toHaveLength(1);
});

test("a failed sign-in shows the server's message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ detail: "Username or password is incorrect." }), { status: 400 })),
  );
  renderAuth("/sign-in");
  await userEvent.type(screen.getByLabelText("Username"), "ruby");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Username or password is incorrect.");
});

test("signing up sends the company name and opens the app", async () => {
  const api = stubApi({ "GET /api/auth/csrf/": undefined, "POST /api/auth/signup/": USER });
  renderAuth("/sign-up");
  await userEvent.type(screen.getByLabelText("Username"), "ruby");
  await userEvent.type(screen.getByLabelText("Password"), "harbour-crane-delay");
  await userEvent.type(screen.getByLabelText("Company name (optional)"), "BuildCo");
  await userEvent.click(form().getByRole("button", { name: "Sign up" }));
  expect(api.sent("POST /api/auth/signup/")).toEqual([
    { username: "ruby", password: "harbour-crane-delay", company_name: "BuildCo" },
  ]);
  expect(await screen.findByText("Signed in home")).toBeInTheDocument();
});

test("a weak password shows the validation message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ non_field_errors: ["This password is too common."] }), { status: 400 })),
  );
  renderAuth("/sign-up");
  await userEvent.type(screen.getByLabelText("Username"), "ruby");
  await userEvent.type(screen.getByLabelText("Password"), "password123");
  await userEvent.click(form().getByRole("button", { name: "Sign up" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("This password is too common.");
});

test("the two pages link to each other", async () => {
  renderAuth("/sign-in");
  await userEvent.click(screen.getByRole("link", { name: "Create an account" }));
  expect(form().getByLabelText("Password")).toBeInTheDocument();
  await userEvent.click(form().getByRole("link", { name: "I already have an account" }));
  expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
});
