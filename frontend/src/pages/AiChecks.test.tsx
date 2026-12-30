import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { AiChecks } from "./AiChecks";

afterEach(() => vi.unstubAllGlobals());

test("it says how many answers were thrown away, and why", async () => {
  stubApi({ "GET /api/projects/p1/ai-problems/": { days: 30, problems: [
    { area: "Contract dates", problem: "The quote isn't in the source", count: 3 }, { area: "Suggestions on events", problem: "The AI didn't answer", count: 1 },
  ] } });
  renderInProject(<AiChecks projectId="p1" />);
  expect(await screen.findByText(/3 were thrown away, and the AI didn't answer once/)).toBeInTheDocument();
  expect(screen.getByText("The quote isn't in the source: 3 (contract dates)")).toBeInTheDocument();
});

test("nothing thrown away is said plainly", async () => {
  stubApi({ "GET /api/projects/p1/ai-problems/": { days: 30, problems: [] } });
  renderInProject(<AiChecks projectId="p1" />);
  expect(await screen.findByText(/none were thrown away\./)).toBeInTheDocument();
});
