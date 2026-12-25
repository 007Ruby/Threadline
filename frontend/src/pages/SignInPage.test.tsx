import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { SignInPage } from "./SignInPage";

afterEach(() => vi.unstubAllGlobals());

test("without Microsoft set up, it shows only the username and password form", async () => {
  stubApi({ "GET /api/auth/options/": { microsoft: false } });
  renderApp(<SignInPage />);
  expect(screen.getByLabelText("Username")).toBeInTheDocument();
  expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByText(/Microsoft/)).not.toBeInTheDocument();
});

test("with Microsoft set up, Continue with Microsoft sits beside the form", async () => {
  stubApi({ "GET /api/auth/options/": { microsoft: true } });
  renderApp(<SignInPage />);
  expect(await screen.findByRole("link", { name: "Continue with Microsoft" })).toHaveAttribute("href", "/api/auth/microsoft/login/?purpose=signin");
  expect(screen.getByLabelText("Password")).toBeInTheDocument();
});

test("a Microsoft sign-in that didn't finish says so", async () => {
  stubApi({ "GET /api/auth/options/": { microsoft: true } });
  renderApp(<SignInPage />, "/sign-in?microsoft=failed");
  expect(await screen.findByRole("alert")).toHaveTextContent("Microsoft sign-in didn’t finish");
});

test("the name at the top goes back to the landing page", () => {
  stubApi({});
  renderApp(<SignInPage />, "/sign-in");
  expect(screen.getByRole("link", { name: "Threadline" })).toHaveAttribute("href", "/");
});
