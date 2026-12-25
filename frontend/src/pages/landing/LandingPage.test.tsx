import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../../App";
import { renderApp } from "../../test/render";
import { reply, stubApi } from "../../test/stubApi";

const USER = { id: "1", username: "ruby", email: "", display_name: "", role: "admin", company_name: "BuildCo" };
const VISITOR = { "GET /api/auth/me/": reply(401, {}), "GET /api/auth/csrf/": undefined, "GET /api/auth/options/": { microsoft: false } };

afterEach(() => vi.unstubAllGlobals());

const form = async () => within(await screen.findByRole("form", { name: "Sign up" }));

test("it shows what Threadline drafts, and both ways in at the top", async () => {
  stubApi(VISITOR);
  renderApp(<App />);
  expect((await screen.findAllByRole("listitem")).map((item) => item.textContent)).toEqual(["Emails", "RFIs", "Notices", "Claims"]);
  const account = within(screen.getByRole("navigation", { name: "Account" }));
  expect(account.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
  expect(account.getByRole("button", { name: "Sign up" })).toBeInTheDocument();
});

test("Sign up at the top scrolls to the form", async () => {
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  stubApi(VISITOR);
  renderApp(<App />);
  await userEvent.click(within(await screen.findByRole("navigation", { name: "Account" })).getByRole("button", { name: "Sign up" }));
  expect(scroll).toHaveBeenCalledWith({ behavior: "smooth" });
  Reflect.deleteProperty(Element.prototype, "scrollIntoView");
});

test("signing up on the landing page opens the app", async () => {
  let signedIn = false;
  const api = stubApi({
    ...VISITOR,
    "GET /api/auth/me/": () => (signedIn ? USER : reply(401, {})),
    "POST /api/auth/signup/": () => { signedIn = true; return USER; },
    "GET /api/projects/": [],
  });
  renderApp(<App />);
  const fields = await form();
  await userEvent.type(fields.getByLabelText("Username"), "ruby");
  await userEvent.type(fields.getByLabelText("Password"), "harbour-crane-delay");
  await userEvent.click(fields.getByRole("button", { name: "Sign up" }));
  expect(api.sent("POST /api/auth/signup/")).toEqual([{ username: "ruby", password: "harbour-crane-delay", company_name: "" }]);
  expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
});

test("a taken username is explained beside the form, which keeps what was typed", async () => {
  stubApi({ ...VISITOR, "POST /api/auth/signup/": reply(400, { username: ["This username is taken."] }) });
  renderApp(<App />);
  const fields = await form();
  await userEvent.type(fields.getByLabelText("Username"), "ruby");
  await userEvent.type(fields.getByLabelText("Password"), "harbour-crane-delay");
  await userEvent.click(fields.getByRole("button", { name: "Sign up" }));
  expect(await fields.findByRole("alert")).toHaveTextContent("This username is taken.");
  expect(fields.getByLabelText("Username")).toHaveValue("ruby");
});

test("Continue with Microsoft appears only when it's set up", async () => {
  stubApi({ ...VISITOR, "GET /api/auth/options/": { microsoft: true } });
  renderApp(<App />);
  expect(await (await form()).findByRole("link", { name: "Continue with Microsoft" })).toHaveAttribute("href", "/api/auth/microsoft/login/?purpose=signin");
});
