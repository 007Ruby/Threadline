import { screen, waitForElementToBeRemoved } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { useSession, useSignIn } from "../../auth/session";
import { renderApp } from "../../test/render";
import { reply, stubApi } from "../../test/stubApi";
import { WelcomeProvider } from "./Welcome";

const USER = { id: "1", username: "ruby", email: "", display_name: "", role: "admin", company_name: "BuildCo" };
const SIGNED_OUT = { "GET /api/auth/me/": reply(401, {}), "GET /api/auth/csrf/": undefined };

afterEach(() => vi.unstubAllGlobals());

function Page() {
  const session = useSession();
  const signIn = useSignIn();
  return (
    <>
      <p>{session.data ? `Hello ${session.data.username}` : "Signed out"}</p>
      <button type="button" onClick={() => signIn.mutate({ username: "ruby", password: "x" })}>Sign in</button>
    </>
  );
}

const open = () => renderApp(<WelcomeProvider><Page /></WelcomeProvider>);

test("signing in plays the thread over the page, which updates underneath", async () => {
  stubApi({ ...SIGNED_OUT, "POST /api/auth/login/": USER });
  open();
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("img", { name: "Threadline" })).toBeInTheDocument();
  expect(await screen.findByText("Hello ruby")).toBeInTheDocument();
});

test("the cover always goes away by itself", async () => {
  stubApi({ ...SIGNED_OUT, "POST /api/auth/login/": USER });
  open();
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await waitForElementToBeRemoved(await screen.findByRole("img", { name: "Threadline" }), { timeout: 3000 });
});

test("a failed sign-in doesn't play it", async () => {
  stubApi({ ...SIGNED_OUT, "POST /api/auth/login/": reply(400, { detail: "Username or password is incorrect." }) });
  open();
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
});

test("people who asked for less motion go straight in", async () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  stubApi({ ...SIGNED_OUT, "POST /api/auth/login/": USER });
  open();
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Hello ruby")).toBeInTheDocument();
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
});
