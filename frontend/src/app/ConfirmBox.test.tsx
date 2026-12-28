import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { sendJson } from "../lib/api";
import { ConfirmBox } from "./ConfirmBox";

afterEach(() => vi.unstubAllGlobals());

/** A server that asks one round of questions at a time, until every key has been agreed to. */
function server(...rounds: { key: string; text: string; reason: boolean }[][]) {
  const calls: Headers[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_path: string, init: RequestInit) => {
    const headers = new Headers(init.headers);
    if (init.method !== "POST") return new Response(null, { status: 204 });
    calls.push(headers);
    const agreed = (headers.get("X-Confirmed") ?? "").split(",");
    const waiting = rounds.find((round) => round.some((question) => !agreed.includes(question.key)));
    return waiting ? new Response(JSON.stringify({ confirm: waiting }), { status: 409 }) : new Response("{\"saved\":true}", { status: 200 });
  }));
  return calls;
}
const odd = { key: "a1", text: "AED 5,000,000 is more than you asked for. Is that right?", reason: false };

test("carrying on sends it again, naming everything agreed to so far", async () => {
  const calls = server([odd], [{ key: "b2", text: "This still has a contract date running.", reason: true }]);
  render(<ConfirmBox />);
  const saving = sendJson("/x/", "POST", { amount: "5000000" });
  expect(await screen.findByText(odd.text)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Go back" })).toHaveFocus();
  await userEvent.click(screen.getByRole("button", { name: "Carry on" }));
  expect(await screen.findByText(/contract date running/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Carry on" })).toBeDisabled(); // It needs a reason.
  await userEvent.type(screen.getByLabelText("Your reason"), "No cost to us");
  await userEvent.click(screen.getByRole("button", { name: "Carry on" }));
  await expect(saving).resolves.toEqual({ saved: true });
  expect(calls.at(-1)!.get("X-Confirmed")).toBe("a1,b2");
  expect(calls.at(-1)!.get("X-Reason")).toBe("No%20cost%20to%20us");
});

test("going back saves nothing and says so", async () => {
  const calls = server([odd]);
  render(<ConfirmBox />);
  const saving = sendJson("/x/", "POST", {}).catch((error: Error) => error.message);
  await userEvent.click(await screen.findByRole("button", { name: "Go back" }));
  expect(await saving).toBe("Nothing was saved.");
  expect(calls).toHaveLength(1);
});
