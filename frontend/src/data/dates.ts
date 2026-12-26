const pad = (value: number) => String(value).padStart(2, "0");

// Dates are stored as YYYY-MM-DD so a timezone can never move them to another day.
export function toIso(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function parseIso(iso: string): Date {
  const [year = 1970, month = 1, day = 1] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function addDays(iso: string, days: number): string {
  const date = parseIso(iso);
  date.setDate(date.getDate() + days);
  return toIso(date);
}

export function formatDate(iso: string): string {
  return parseIso(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function monthGrid(year: number, month: number): string[] {
  // Weeks start on Monday. Includes the days needed to fill the first and last weeks.
  const first = new Date(year, month, 1);
  const start = addDays(toIso(first), -((first.getDay() + 6) % 7));
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const offset = (first.getDay() + 6) % 7;
  const cells = Math.ceil((offset + daysInMonth) / 7) * 7;
  return Array.from({ length: cells }, (_, index) => addDays(start, index));
}

/** Whole days from today to a date: negative once it has passed. */
export function daysUntil(iso: string, today: Date = new Date()): number {
  const start = parseIso(toIso(today));
  return Math.round((parseIso(iso).getTime() - start.getTime()) / 86_400_000);
}

/** How long is left, in words, and how urgent that is: due (a week or less, or late), soon (three weeks), later. */
export function timeLeft(iso: string, today: Date = new Date()): { text: string; urgency: "due" | "soon" | "later" } {
  const days = daysUntil(iso, today);
  const text =
    days < -1 ? `${-days} days late` : days === -1 ? "1 day late" : days === 0 ? "due today" : days === 1 ? "due tomorrow" : `in ${days} days`;
  return { text, urgency: days <= 7 ? "due" : days <= 21 ? "soon" : "later" };
}

const SHORT = { month: "short", year: "numeric" } as const;

/** "Aug 2026": a month in a list or graph, always with its year. */
export const monthYear = (iso: string) => parseIso(iso).toLocaleDateString("en-GB", SHORT).replace("Sept", "Sep");

/** "7 Sep 2026": an exact date in a list or graph. */
export const exactDay = (iso: string) => parseIso(iso).toLocaleDateString("en-GB", { day: "numeric", ...SHORT }).replace("Sept", "Sep");

export function monthLabel(iso: string): string {
  return parseIso(iso).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
}

/** A date the way people say it: "8 December", with the year only when it isn't this one. */
export function dayLabel(iso: string, today: Date = new Date()): string {
  const date = parseIso(iso);
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "long", ...(date.getFullYear() === today.getFullYear() ? {} : { year: "numeric" }) });
}

/** Reads after a name: "Notice due in 5 days", "Notice due today", "Notice 3 days late". */
export function dueWords(iso: string, today: Date = new Date()): string {
  const { text } = timeLeft(iso, today);
  return text.startsWith("in ") ? `due ${text}` : text;
}

/** "October", or "October 2025" once it isn't this year. */
export function monthName(iso: string, today: Date = new Date()): string {
  const date = parseIso(iso);
  return date.toLocaleDateString("en-GB", { month: "long", ...(date.getFullYear() === today.getFullYear() ? {} : { year: "numeric" }) });
}
