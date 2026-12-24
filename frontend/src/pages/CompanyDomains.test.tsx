import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { CompanyDomains } from "./CompanyDomains";

afterEach(() => vi.unstubAllGlobals());
const URL = "/api/auth/company/domains/";

test("an administrator confirms the suggested domains", async () => {
  const api = stubApi({
    [`GET ${URL}`]: { domains: [], suggested: ["buildco.example"], can_edit: true },
    [`PUT ${URL}`]: { domains: ["buildco.example", "buildco-me.example"], suggested: ["buildco.example"], can_edit: true },
  });
  renderApp(<CompanyDomains />);
  const input = await screen.findByLabelText("Domains, separated by commas");
  expect(input).toHaveValue("buildco.example");
  expect(screen.getByText(/Suggested from your team/)).toBeInTheDocument();
  await userEvent.type(input, ", buildco-me.example");
  await userEvent.click(screen.getByRole("button", { name: "Save domains" }));
  expect(api.sent(`PUT ${URL}`)).toEqual([{ domains: ["buildco.example", "buildco-me.example"] }]);
  expect(await screen.findByRole("status")).toHaveTextContent("Domains saved.");
});

test("members see the domains but can't change them", async () => {
  stubApi({ [`GET ${URL}`]: { domains: ["buildco.example"], suggested: [], can_edit: false } });
  renderApp(<CompanyDomains />);
  expect(await screen.findByLabelText("Domains, separated by commas")).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Save domains" })).not.toBeInTheDocument();
});

test("the setting explains what the domains are for, without labelling anything internal", async () => {
  stubApi({ [`GET ${URL}`]: { domains: ["buildco.example"], suggested: [], can_edit: true } });
  renderApp(<CompanyDomains />);
  const panel = await screen.findByRole("region", { name: "Company email domains" });
  expect(panel).toHaveTextContent("tell which emails stayed inside your company");
  expect(panel).toHaveTextContent("Public providers such as gmail.com can’t be added.");
});
