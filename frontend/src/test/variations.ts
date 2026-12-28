import type { EventDetail, NextStep, TimelineEntry, VariationDetails } from "../api/types";

/** What a variation adds to its event, where the Engineer agreed less than was asked for. */
export const VARIATION: VariationDetails = {
  reference: "EI-038", instructed_on: "2026-11-09", in_writing: true, stage: "decide", status: "Not agreed", asked: { amount: 310000, days: 9, on: "2026-11-12" }, answer: "less",
  agreed: { amount: 205000, days: 0, on: "2026-12-24" }, rest_accepted: false, notice_not_needed: false, claimed: false, payment: null,
};

export const CHANGE_EVENT: EventDetail = {
  id: "e1", title: "Rooftop plant move", description: "Move the plant to Building C.", occurred_on: null, status: "open", timeline: [], references: ["EI-038"], variation: VARIATION,
};

export const variationStep = (kind: NextStep["kind"], overrides: Partial<NextStep> = {}): NextStep => ({
  id: kind, kind, title: `The ${kind} step`, text: "What it's about.", due_date: null, deadline_id: null, date_changed: false, why: null, waiting: false, ...overrides,
});

export const trailRow = (overrides: Partial<TimelineEntry>): TimelineEntry => ({ id: "r1", kind: "milestone", date: "2026-12-24", title: "Not agreed", body: "", responds_to_id: null, status: null, ...overrides });
