import type { EventRef } from "../../api/types";

/** Where a source opens: the clause with its words highlighted, or the record on its event. */
export const clauseLink = (chunkId: string, quote: string) => `/contract?chunk=${chunkId}&quote=${encodeURIComponent(quote)}`;
export const recordLink = (eventId: string, itemId: string) => `/events/${eventId}?item=${itemId}`;

/** The page of an event or a payment, opened at one of its records when there's one to point out. */
export function homeLink(home: Pick<EventRef, "id" | "payment_id">, itemId?: string | null) {
  const page = home.payment_id ? `/payments?payment=${home.payment_id}` : `/events/${home.id}`;
  return itemId ? `${page}${page.includes("?") ? "&" : "?"}item=${itemId}` : page;
}
