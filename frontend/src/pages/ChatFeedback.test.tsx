import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ChatMessage } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ChatbotPage } from "./ChatbotPage";

const P = "/api/projects/p1";
const ANSWER: ChatMessage = { id: "m2", role: "assistant", content: "Answer", created_at: "", citations: [], rating: null };
const routes = (answer: ChatMessage) => ({
  [`GET ${P}/chats/`]: [{ id: "t1", title: "Q", updated_at: "" }],
  [`GET ${P}/chat/skills/`]: [],
  [`GET ${P}/events/`]: [],
  [`GET ${P}/chats/t1/`]: { id: "t1", title: "Q", messages: [answer] },
});

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

test("an answer can be marked helpful", async () => {
  const api = stubApi({ ...routes(ANSWER), [`POST ${P}/chats/messages/m2/rating/`]: { rating: 1 } });
  renderInProject(<ChatbotPage />, "/chatbot?thread=t1");
  await userEvent.click(await screen.findByRole("button", { name: "👍 Helpful" }));
  expect(api.sent(`POST ${P}/chats/messages/m2/rating/`)).toEqual([{ rating: 1 }]);
});

test("not helpful opens a report on that answer", async () => {
  const api = stubApi({ ...routes(ANSWER), [`POST ${P}/reports/`]: {} });
  renderInProject(<ChatbotPage />, "/chatbot?thread=t1");
  await userEvent.click(await screen.findByRole("button", { name: "👎 Not helpful" }));
  await userEvent.type(screen.getByLabelText("Comments (optional)"), "Ignored Part II");
  await userEvent.click(screen.getByRole("checkbox", { name: /Escalate/ }));
  await userEvent.click(screen.getByRole("button", { name: "Send report" }));
  expect(api.sent(`POST ${P}/reports/`)).toEqual([{ kind: "chat_answer", target_id: "m2", comment: "Ignored Part II", escalate: true }]);
});

test("an answer already reported says so", async () => {
  stubApi(routes({ ...ANSWER, rating: -1 }));
  renderInProject(<ChatbotPage />, "/chatbot?thread=t1");
  expect(await screen.findByText("Reported as not helpful.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "👎 Not helpful" })).toBeNull();
});

test("figures that aren't in the records are named under the answer", async () => {
  stubApi(routes({ ...ANSWER, unsourced: ["45 days", "AED 12,000"] }));
  renderInProject(<ChatbotPage />, "/chatbot?thread=t1");
  expect(await screen.findByText(/45 days; AED 12,000\. Check before you rely on them\./)).toHaveTextContent(/^Not written in your records/);
});
