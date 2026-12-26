import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { HealthStep, PaymentRow } from "../../api/types";
import { renderInProject } from "../../test/project";
import { averageWords, certificationCell, panel, paymentCell, scaleFor } from "./health";
import { PaymentHealth } from "./PaymentHealth";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => vi.useRealTimers());

const NONE: HealthStep = { state: "not_started", days: null, due: null, on: null };
const EARLY: HealthStep = { state: "early", days: -5, due: "2026-10-05", on: "2026-09-30" };
const LATE: HealthStep = { state: "late", days: 24, due: "2026-10-02", on: "2026-10-26" };
const WAITING: HealthStep = { state: "still_late", days: 54, due: "2026-11-02", on: null };
const row = (id: string, month: string, certification: HealthStep, payment: HealthStep): PaymentRow => ({
  id, month, month_label: month, asked: 100, certified: 100, paid: 0, status: "", stage: "waiting_payment", overdue: 0, refused: 0,
  due: { statement: null, ipc: null, payment: null }, no_tax_invoice: false, event_id: null, follow_up_item_id: null, health: { certification, payment },
});
const ROWS = [row("d", "2026-12-01", NONE, NONE), row("a", "2026-08-01", EARLY, WAITING), row("j", "2026-07-01", { ...EARLY, state: "on_time", days: 0 }, LATE)];
const HEALTH = { certification: { against: "deadline" as const, days: -3, count: 2, still_waiting: 0 }, payment: { against: "deadline" as const, days: 39, count: 2, still_waiting: 1 } };

test("it's folded away, then opens with the two averages", async () => {
  renderInProject(<PaymentHealth payments={ROWS} health={HEALTH} />);
  expect(screen.queryByText(/on average/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Payment health" }));
  expect(screen.getByText("Payments 39 days late on average, counting 1 still waiting.")).toBeInTheDocument();
  expect(screen.getByText("Certifications 3 days early on average.")).toBeInTheDocument();
});

test("the words underneath follow the month you point at", async () => {
  renderInProject(<PaymentHealth payments={ROWS} health={HEALTH} />);
  await userEvent.click(screen.getByRole("button", { name: "Payment health" }));
  expect(screen.getByText(/The IPC was due by/).closest("p")).toHaveTextContent("Aug 2026. The IPC was due by 5 Oct 2026 and was certified on 30 Sep 2026. The money was due by 2 Nov 2026 and hasn't all arrived. Open Aug 2026");
  await userEvent.hover(screen.getByRole("button", { name: "Payment, Jul 2026: 24 days late" }));
  expect(screen.getByText(/The money was due by/).closest("p")).toHaveTextContent("The money was due by 2 Oct 2026 and arrived on 26 Oct 2026.");
  expect(screen.getByRole("link", { name: "Open Jul 2026" })).toHaveAttribute("href", "/payments?payment=j");
  // December has no statement, so there's nothing to draw yet.
  expect(screen.queryByRole("button", { name: /Dec 2026/ })).not.toBeInTheDocument();
});

test("with nothing sent yet there's no health to show", () => {
  renderInProject(<PaymentHealth payments={[ROWS[0]!]} health={{ certification: null, payment: null }} />);
  expect(screen.queryByRole("button", { name: "Payment health" })).not.toBeInTheDocument();
});

test("late rises from the deadline and early falls, to one scale", () => {
  const scale = scaleFor([EARLY, LATE, WAITING]);
  const { line, bars } = panel([EARLY, LATE, WAITING], scale);
  expect(bars.map((bar) => bar.top < line)).toEqual([false, true, true]);
  expect(bars[2]!.height / bars[1]!.height).toBeCloseTo(54 / 24, 1);
  expect(scaleFor([{ ...LATE, days: 540 }]) * 540).toBeCloseTo(135); // A very late month doesn't stretch the page.
});

test("a contract with no deadline never says late", () => {
  const took: HealthStep = { state: "took", days: 26, due: null, on: "2026-08-02" };
  const waiting: HealthStep = { state: "waiting", days: 90, due: null, on: null };
  expect(averageWords("Certifications", { against: "none", days: 26, count: 1, still_waiting: 0 })).toBe("Certifications take 26 days on average. The contract gives no deadline for them.");
  expect(certificationCell(row("x", "2026-06-01", took, waiting))).toEqual({ text: "Took 26 days", note: "Certified 2 Aug 2026", tone: "quiet" });
  expect(paymentCell(row("x", "2026-06-01", took, waiting))).toEqual({ text: "Certified 90 days ago", note: "The contract gives no deadline", tone: "quiet" });
});

test("before a statement, the table says where the month is", () => {
  expect(certificationCell(ROWS[0]!)).toEqual({ text: "Statement not sent", note: "The month ends on 31 Dec 2026", tone: "quiet" });
  expect(certificationCell(row("n", "2026-11-01", NONE, NONE)).note).toBe("Ready to send");
  expect(paymentCell(ROWS[0]!).text).toBe("");
});
