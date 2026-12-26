import type { TimelineEntry, VariationDetail, VariationStep } from "../api/types";

/** One variation where the Engineer agreed less than was asked for. Shared by the tests of its page and its list. */
export const VARIATION: VariationDetail = {
  id: "v1", title: "Rooftop plant move", reference: "EI-038", description: "Move the plant to Building C.", file_id: "f1", instructed_on: "2026-11-09", in_writing: true,
  stage: "decide", status: "Not agreed", asked: { amount: 310000, days: 9, on: "2026-11-12" }, answer: "less", agreed: { amount: 205000, days: 0, on: "2026-12-24" },
  event: null, payment: null, closed_on: null, rest_accepted: false, notice_not_needed: false, binned: false, references: ["EI-038"], timeline: [], next: { items: [], settled: [] },
};

export const variationStep = (kind: VariationStep["kind"], overrides: Partial<VariationStep> = {}): VariationStep => ({
  id: kind, kind, title: `The ${kind} step`, text: "What it's about.", short: "", due_date: null, deadline_id: null, date_changed: false, why: null, waiting: false,
  variation: { id: "v1", title: "Rooftop plant move" }, ...overrides,
});

export const trailRow = (overrides: Partial<TimelineEntry>): TimelineEntry => ({ id: "r1", kind: "milestone", date: "2026-12-24", title: "Not agreed", body: "", responds_to_id: null, status: null, ...overrides });
