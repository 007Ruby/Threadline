import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { AI_SOURCE, AI_WHY } from "../test/sources";
import { stubApi } from "../test/stubApi";
import { WhyButton } from "./sources/WhyButton";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

test("the Why? popup shows a hand-set date beside the calculated one", async () => {
  stubApi({ [`GET ${P}/deadlines/d1/source/`]: { ...AI_SOURCE, why: { ...AI_WHY, changed: { to: "2026-12-20", reason: "Agreed" } } } });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  expect(await screen.findByRole("group", { name: "Why this date" })).toHaveTextContent(/28 calendar days is 1 December.*Then changed by hand to 20 December.*: Agreed/);
});
