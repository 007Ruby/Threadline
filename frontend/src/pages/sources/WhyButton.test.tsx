import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../../test/project";
import { AI_SOURCE, AI_WHY } from "../../test/sources";
import { stubApi } from "../../test/stubApi";
import { WhyButton } from "./WhyButton";

const P = "/api/projects/p1";
const NAME = { name: "Why is this due?" };
afterEach(() => vi.unstubAllGlobals());

test("a list opens the same explanation as What's next, and only then loads it", async () => {
  const api = stubApi({ [`GET ${P}/deadlines/d1/source/`]: AI_SOURCE });
  renderInProject(<WhyButton deadlineId="d1" />);
  expect(api.sent(`GET ${P}/deadlines/d1/source/`)).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", NAME));
  const why = await screen.findByRole("group", { name: "Why this date" });
  expect(why).toHaveTextContent("Suggested by the AI and accepted by ruby. The delay started the notice period.");
  expect(screen.getByRole("link", { name: "Open Part I, 20.1 Contractor's Claims" })).toHaveAttribute("href", "/contract?chunk=k2&quote=not%20later%20than%2028%20days");
  expect(screen.getByRole("link", { name: "Open it" })).toHaveAttribute("href", "/events/e1?item=i1");
  await userEvent.click(screen.getByRole("button", NAME));
  expect(screen.queryByRole("group")).not.toBeInTheDocument();
});

test("a payment's date brings its own explanation", async () => {
  stubApi({});
  renderInProject(<WhyButton why={{ ...AI_WHY, origin: "contract", record: null, started: "The month's work ended", place: { title: "December payment", link: "/payments?payment=o1" } }} />);
  await userEvent.click(screen.getByRole("button", NAME));
  expect(screen.getByRole("link", { name: "Open December payment" })).toHaveAttribute("href", "/payments?payment=o1");
});
