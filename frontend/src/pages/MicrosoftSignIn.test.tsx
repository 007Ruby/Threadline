import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderApp } from "../test/render";
import { reply, stubApi } from "../test/stubApi";
import { MicrosoftConnect } from "./MicrosoftConnect";
import { MicrosoftFinishPage } from "./MicrosoftFinishPage";

afterEach(() => vi.unstubAllGlobals());

const finishPage = () =>
  renderApp(<Routes><Route path="/sign-in/microsoft" element={<MicrosoftFinishPage />} /><Route path="/" element={<p>Home</p>} /></Routes>, "/sign-in/microsoft");
const ME = { id: "u1", username: "sara", email: "sara@buildco.example", display_name: "Sara Khan", role: "admin", company_name: "BuildCo", microsoft_connected: true };

test("the first person from an organisation chooses a username and names the company", async () => {
  const api = stubApi({
    "GET /api/auth/microsoft/pending/": { name: "Sara Khan", email: "sara@buildco.example", needs_company: true },
    "POST /api/auth/microsoft/pending/": ME,
  });
  finishPage();
  expect(await screen.findByRole("heading", { name: "Welcome, Sara Khan" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Username"), "Sara");
  expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();  // The company needs a name first.
  await userEvent.type(screen.getByLabelText("Company name"), "BuildCo");
  await userEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(api.sent("POST /api/auth/microsoft/pending/")).toEqual([{ username: "sara", company_name: "BuildCo" }]);
  expect(await screen.findByText("Home")).toBeInTheDocument();
});

test("a colleague from the same organisation only chooses a username", async () => {
  stubApi({ "GET /api/auth/microsoft/pending/": { name: "Omar Ali", email: "omar@buildco.example", needs_company: false } });
  finishPage();
  expect(await screen.findByText(/You’ll join your organisation’s company/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Company name")).not.toBeInTheDocument();
});

test("a taken username is explained, and an expired sign-in starts again", async () => {
  stubApi({
    "GET /api/auth/microsoft/pending/": { name: "Sara", email: "", needs_company: false },
    "POST /api/auth/microsoft/pending/": reply(400, { username: ["This username is taken."] }),
  });
  finishPage();
  await userEvent.type(await screen.findByLabelText("Username"), "ruby");
  await userEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("This username is taken.");
  vi.unstubAllGlobals();
  stubApi({});
  finishPage();
  expect(await screen.findByText("This Microsoft sign-in has expired.")).toBeInTheDocument();
});

test("Settings offers Connect Microsoft, and says when it's connected or taken", async () => {
  stubApi({ "GET /api/auth/options/": { microsoft: true }, "GET /api/auth/me/": { ...ME, microsoft_connected: false } });
  renderApp(<MicrosoftConnect />, "/settings?microsoft=taken");
  expect(await screen.findByRole("link", { name: "Connect Microsoft" })).toHaveAttribute("href", "/api/auth/microsoft/login/?purpose=connect");
  expect(screen.getByRole("status")).toHaveTextContent("already connected to another Threadline account");
  vi.unstubAllGlobals();
  stubApi({ "GET /api/auth/options/": { microsoft: true }, "GET /api/auth/me/": ME });
  renderApp(<MicrosoftConnect />, "/settings?microsoft=connected");
  expect(await screen.findByText(/^Connected\./)).toBeInTheDocument();
});

test("Settings shows nothing about Microsoft when it isn't set up", async () => {
  stubApi({ "GET /api/auth/options/": { microsoft: false }, "GET /api/auth/me/": ME });
  renderApp(<MicrosoftConnect />);
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("region", { name: "Microsoft sign-in" })).not.toBeInTheDocument();
});
