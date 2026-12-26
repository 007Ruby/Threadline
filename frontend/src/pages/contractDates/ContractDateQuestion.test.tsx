import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractDate } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { ContractDateCheck } from "./ContractDateCheck";

afterEach(() => vi.unstubAllGlobals());

const reply = (suggested: Partial<NonNullable<ContractDate["suggested"]>> | null) => ({
  dates: [{ rule: "variation_reply", label: "Engineer's answer on a variation", status: "to_check", suggested }], can_edit: true,
});

test("a contract that gives no number of days is asked about by name, with its clause", async () => {
  stubApi({ "GET /api/projects/p1/contract-dates/": reply({ state: "no_fixed_period", question: "", clause: { chunk_id: "c1", label: "13.3", quote: "The Engineer shall respond" } }) });
  renderInProject(<ContractDateCheck rule="variation_reply" />);
  expect(await screen.findByText(/your contract gives no number of days for this/)).toHaveTextContent(/^Engineer's answer on a variation:/);
  expect(screen.getByRole("link", { name: "See clause" })).toHaveAttribute("href", "/contract?chunk=c1&quote=The%20Engineer%20shall%20respond");
});

test("one that isn't known yet says which", async () => {
  stubApi({ "GET /api/projects/p1/contract-dates/": reply(null) });
  renderInProject(<ContractDateCheck rule="variation_reply" />);
  expect(await screen.findByText(/doesn't know how long your contract gives/)).toHaveTextContent(/^Engineer's answer on a variation:/);
});
