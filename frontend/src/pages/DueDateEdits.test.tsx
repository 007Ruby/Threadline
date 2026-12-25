import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { AI_SOURCE } from "../test/sources";
import { stubApi } from "../test/stubApi";
import { WhyButton } from "./sources/WhyButton";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

test("the Why? popup shows a hand-set date beside the calculated one", async () => {
  stubApi({ [`GET ${P}/deadlines/d1/source/`]: { ...AI_SOURCE, calculated_due_date: "2026-12-01", override: { date: "2026-12-20", reason: "Agreed" } } });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  expect(await screen.findByRole("dialog")).toHaveTextContent("Changed by hand to 20 Dec 2026 (calculated: 01 Dec 2026): Agreed");
});
