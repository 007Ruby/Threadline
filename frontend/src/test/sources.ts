import type { DueDateSource, DueWhy } from "../api/types";

/** Why an AI due date is what it is, shared by tests of Why? and of reporting. */
export const AI_WHY: DueWhy = {
  clause: { chunk_id: "k2", label: "Part I, 20.1 Contractor's Claims", quote: "not later than 28 days" },
  record: { item_id: "i1", title: "Drawings late", date: "2026-11-03", link: "/events/e1?item=i1" },
  started: "The date was set by hand", start: "2026-11-03", start_label: "", days: 28, basis: "calendar", due: "2026-12-01", origin: "ai",
  entered_by: null, target_by: null, changed: null, accepted_by: "ruby", reason: "The delay started the notice period.", place: { title: "Late drawings", link: "/events/e1" },
};

export const AI_SOURCE: DueDateSource = {
  id: "d1", action: "Give notice of claim", due_date: "2026-12-01", start_date: "2026-11-03", period_days: 28,
  day_basis: "calendar", origin: "ai", reason: "The delay started the notice period.", confirmed_by: "ruby",
  clause: { chunk_id: "k2", label: "Part I, 20.1 Contractor's Claims", quote: "not later than 28 days" },
  start_record: { item_id: "i1", event_id: "e1", title: "Drawings late", date: "2026-11-03" }, why: AI_WHY,
};
