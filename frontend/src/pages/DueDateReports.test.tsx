import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { AI_SOURCE, AI_WHY } from "../test/sources";
import { WhyButton } from "./sources/WhyButton";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

test("an AI source can be reported as wrong from its Why? popup", async () => {
  const api = stubApi({ [`GET ${P}/deadlines/d1/source/`]: AI_SOURCE, [`POST ${P}/reports/`]: {} });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  await userEvent.click(await screen.findByRole("button", { name: "This source is wrong" }));
  await userEvent.type(screen.getByLabelText("Comments (optional)"), "This is 20.2, not 20.1");
  await userEvent.click(screen.getByRole("button", { name: "Send report" }));
  expect(api.sent(`POST ${P}/reports/`)).toEqual([
    { kind: "wrong_source", target_id: "d1", comment: "This is 20.2, not 20.1", escalate: false },
  ]);
});

test("a person's own due date has no This source is wrong button", async () => {
  stubApi({ [`GET ${P}/deadlines/d1/source/`]: { ...AI_SOURCE, why: { ...AI_WHY, origin: "manual", accepted_by: null, entered_by: "ruby" } } });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  await screen.findByText(/ruby added this date/);
  expect(screen.queryByRole("button", { name: "This source is wrong" })).toBeNull();
});
