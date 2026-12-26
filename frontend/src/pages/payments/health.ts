import type { HealthAverage, HealthStep, PaymentRow } from "../../api/types";
import { daysUntil, dueWords, exactDay, monthYear, parseIso, toIso } from "../../data/dates";

const days = (count: number) => `${count} ${count === 1 ? "day" : "days"}`;

/** "6 days late", "3 days early" or "On time". */
export function against(count: number) {
  return count > 0 ? `${days(count)} late` : count < 0 ? `${days(-count)} early` : "On time";
}

export interface Cell { text: string; note: string; tone: "late" | "good" | "quiet" }

const LATE = ["late", "still_late"];
const DONE = ["late", "early", "on_time"];

function cell(step: HealthStep, done: string, since: string): Cell {
  const { state, due, on } = step;
  if (state === "took") return { text: `Took ${days(step.days!)}`, note: `${done} ${exactDay(on!)}`, tone: "quiet" };
  if (DONE.includes(state)) return { text: against(step.days!), note: `${done} ${exactDay(on!)}`, tone: state === "late" ? "late" : "good" };
  if (state === "still_late") return { text: against(step.days!), note: `Was due ${exactDay(due!)}`, tone: "late" };
  if (due) return { text: step.days === 0 ? "Due today" : `Due in ${days(-step.days!)}`, note: `By ${exactDay(due)}`, tone: "quiet" };
  return { text: `${since} ${days(step.days!)} ago`, note: "The contract gives no deadline", tone: "quiet" };
}

/** The certificate column. Before there's a statement there's nothing to certify, so it says where the statement is. */
export function certificationCell(row: PaymentRow): Cell {
  const { certification } = row.health!;
  if (certification.state !== "not_started") return cell(certification, "Certified", "Sent");
  const due = row.due.statement;
  if (due) return { text: `Statement ${dueWords(due)}`, note: "", tone: daysUntil(due) < 0 ? "late" : "quiet" };
  const start = parseIso(row.month);
  const end = toIso(new Date(start.getFullYear(), start.getMonth() + 1, 0));
  return { text: "Statement not sent", note: daysUntil(end) >= 0 ? `The month ends on ${exactDay(end)}` : "Ready to send", tone: "quiet" };
}

/** The money column. It can't be early or late until there's a certificate to pay. */
export function paymentCell(row: PaymentRow): Cell {
  const { payment, certification } = row.health!;
  if (payment.state === "not_started") return { text: certification.state === "not_started" ? "" : "Waiting for the IPC", note: "", tone: "quiet" };
  const found = cell(payment, "Paid", "Certified");
  return row.no_tax_invoice ? { ...found, note: `${found.note}, no tax invoice yet` } : found;
}

/** "Payments 21 days late on average, counting 1 still waiting." */
export function averageWords(name: string, average: HealthAverage | null) {
  if (!average) return `No ${name.toLowerCase()} to measure yet.`;
  const { days: count, still_waiting: waiting } = average;
  const words = average.against === "none" ? `take ${days(count)} on average. The contract gives no deadline for them`
    : `${count === 0 ? "on time" : against(count)} on average${waiting ? `, counting ${waiting} still waiting` : ""}`;
  return `${name} ${words}.`;
}

/** One month in full, under the graph. */
export function monthWords(row: PaymentRow) {
  const { certification: ipc, payment: money } = row.health!;
  const step = (found: HealthStep, what: string, ended: string, not: string) => {
    const due = found.due ? `${what} was due by ${exactDay(found.due)} and ` : `${what} `;
    if (found.on) return `${due}${ended} on ${exactDay(found.on)}.`;
    return found.due && found.state === "waiting" ? `${what} is due by ${exactDay(found.due)}.` : `${due}${not}.`;
  };
  return [
    step(ipc, "The IPC", "was certified", "hasn't been certified"),
    money.state === "not_started" ? "The money can't be judged until the IPC arrives." : step(money, "The money", "arrived", "hasn't all arrived"),
  ].join(" ");
}

export interface Bar { top: number; height: number; labelTop: number; label: string; look: "late" | "waiting" | "early" | "took" | "none" }
export interface Panel { height: number; line: number; bars: Bar[] }

const TALLEST = 135;
const LABEL = 22;

const up = (step: HealthStep) => (LATE.includes(step.state) || step.state === "took" ? step.days! : 0);
const down = (step: HealthStep) => (step.state === "early" ? -step.days! : 0);

/** Pixels per day. The same for both graphs, so 20 days looks the same for the Engineer and the Employer. */
export const scaleFor = (steps: HealthStep[]) => Math.min(2.5, TALLEST / Math.max(1, ...steps.map(up), ...steps.map(down)));

/** Bars around the deadline: late goes up from it, early goes down. With no deadline, a bar shows how long it took. */
export function panel(steps: HealthStep[], scale: number): Panel {
  const highest = Math.max(0, ...steps.map(up));
  const lowest = Math.max(0, ...steps.map(down));
  const line = Math.round(highest * scale) + LABEL + 4;
  return {
    line, height: line + Math.round(lowest * scale) + LABEL + 6,
    bars: steps.map((step) => {
      const rise = Math.round(up(step) * scale);
      const drop = Math.round(down(step) * scale);
      const label = step.state === "not_started" ? "No IPC yet" : step.state === "took" ? `${step.days}` : step.state === "waiting" ? (step.due ? "Not due yet" : "Waiting")
        : step.days === 0 ? "On time" : `${Math.abs(step.days!)} ${step.days! > 0 ? "late" : "early"}`;
      const look = step.state === "still_late" ? "waiting" : step.state === "late" ? "late" : step.state === "early" ? "early" : step.state === "took" ? "took" : "none";
      return { top: rise ? line - rise : line, height: rise || drop, labelTop: rise ? line - rise - LABEL : line + drop + 5, label, look };
    }),
  };
}

/** What a screen reader says for one bar. */
export const barName = (what: string, row: PaymentRow, bar: Bar) => `${what}, ${monthYear(row.month)}: ${bar.look === "took" ? `took ${bar.label} days` : bar.look === "late" || bar.look === "waiting" || bar.look === "early" ? bar.label.replace(" ", " days ") : bar.label.toLowerCase()}`;
