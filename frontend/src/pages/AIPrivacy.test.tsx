import { screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ChatMessage } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ChatbotPage } from "./ChatbotPage";

const P = "/api/projects/p1";
const QUESTION: ChatMessage = { id: "m1", role: "user", content: "Why did TC-1 fail?", created_at: "", citations: [] };
const answer = (extra: Partial<ChatMessage>): ChatMessage => ({
  id: "m2", role: "assistant", created_at: "", content: "The gearbox failed [I1]. Its service was postponed (private record) [I2].",
  citations: [
    { key: "I1", kind: "item", label: "TC-1 out of service", excerpt: "", event_id: "e1", item_id: "i1", private: false },
    { key: "I2", kind: "item", label: "TC-1 service record", excerpt: "", event_id: "e1", item_id: "i2", private: true },
  ],
  private_in_reach: true, ...extra,
});

function openChat(message: ChatMessage) {
  localStorage.setItem("chat-thread-p1", "t1");
  stubApi({
    [`GET ${P}/chats/`]: [{ id: "t1", title: "TC-1", updated_at: "" }],
    [`GET ${P}/chat/skills/`]: [],
    [`GET ${P}/events/`]: [],
    [`GET ${P}/chats/t1/`]: { id: "t1", title: "TC-1", messages: [QUESTION, message] },
  });
  renderInProject(<ChatbotPage />);
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

test("an answer that used your private records names them and locks each citation", async () => {
  openChat(answer({}));
  const note = await screen.findByRole("note");
  expect(note).toHaveTextContent("This answer uses records only you can see: TC-1 service record.");
  expect(screen.getByRole("link", { name: "🔒[I2]" })).toHaveAttribute("title", "TC-1 service record (only you can see this)");
  expect(screen.getByRole("link", { name: "[I1]" })).toBeInTheDocument();
});

test("private records within reach but not cited still get a warning", async () => {
  openChat(answer({ content: "The gearbox failed [I1].", citations: [answer({}).citations[0]!] }));
  expect(await screen.findByRole("note")).toHaveTextContent("Records only you can see were available to this answer.");
});

test("an answer from shared records only has no warning", async () => {
  openChat(answer({ content: "The gearbox failed [I1].", citations: [answer({}).citations[0]!], private_in_reach: false }));
  await screen.findByRole("link", { name: "[I1]" });
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
});
