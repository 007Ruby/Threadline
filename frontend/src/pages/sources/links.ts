/** Where a source opens: the clause with its words highlighted, or the record on its event. */
export const clauseLink = (chunkId: string, quote: string) => `/contract?chunk=${chunkId}&quote=${encodeURIComponent(quote)}`;
export const recordLink = (eventId: string, itemId: string) => `/events/${eventId}?item=${itemId}`;
