import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EmailForwarding } from "./EmailForwarding";

const P = "/api/projects/p1";
const OFF = { active: false, address: "" };

afterEach(() => vi.unstubAllGlobals());

test("anyone turns forwarding on for their own mailbox and sees the URL once", async () => {
  const api = stubApi({
    [`GET ${P}/forwarding/`]: OFF,
    [`POST ${P}/forwarding/`]: { active: true, address: "commercial@buildco.example", url: "http://x/api/inbound/email/s3cret/" },
  });
  renderInProject(<EmailForwarding projectId="p1" />);
  expect(await screen.findByRole("status")).toHaveTextContent("Off.");
  await userEvent.type(screen.getByLabelText("Your email address"), "commercial@buildco.example");
  await userEvent.click(screen.getByRole("button", { name: "Turn on forwarding" }));
  expect(api.sent(`POST ${P}/forwarding/`)).toEqual([{ address: "commercial@buildco.example" }]);
  expect(await screen.findByDisplayValue("http://x/api/inbound/email/s3cret/")).toBeInTheDocument();
});

test("an active project offers a new URL or turning it off", async () => {
  const api = stubApi({ [`GET ${P}/forwarding/`]: { active: true, address: "a@b.example" }, [`DELETE ${P}/forwarding/`]: OFF });
  renderInProject(<EmailForwarding projectId="p1" />);
  expect(await screen.findByRole("status")).toHaveTextContent("Emails from a@b.example are recorded as sent.");
  expect(screen.getByRole("button", { name: "Make a new URL" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Turn off" }));
  expect(api.sent(`DELETE ${P}/forwarding/`)).toHaveLength(1);
});

test("forwarding is about your own mailbox, and says your emails stay private until filed", async () => {
  stubApi({ [`GET ${P}/forwarding/`]: OFF });
  renderInProject(<EmailForwarding projectId="p1" />);
  expect(await screen.findByRole("status")).toHaveTextContent("Off. None of your emails are being received.");
  expect(screen.getByRole("heading", { name: "Your email forwarding" })).toBeInTheDocument();
  expect(screen.getByText(/You connect one mailbox for all your projects/)).toHaveTextContent("Your emails stay private until you file them.");
});
