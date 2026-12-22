import type { Draft } from "../api/types";

/** A written claim with an external fact, an internal fact, an unsourced sentence and a sentence from a comment. */
export function sampleDraft(changes: Partial<Draft> = {}): Draft {
  return {
    id: "d1", kind: "claim", title: "Claim: TC-1 breakdown", status: "ready", error: "",
    event: { id: "e1", title: "Crane breakdown" },
    follow_up: false, follow_up_suggested: false, versions: [1], latest: 1,
    version: {
      number: 1, note: "", created_at: "2026-12-14T08:00:00Z",
      sections: [{
        heading: "Facts",
        sentences: [
          { id: "S1", text: "The slewing gearbox failed on 9 December.", facts: ["F1"], unsourced: false, from_comments: false, rejected: false },
          { id: "S2", text: "Two crews stood by for three days.", facts: ["F2"], unsourced: false, from_comments: false, rejected: false },
          { id: "S3", text: "The crane was struck by lightning.", facts: [], unsourced: true, from_comments: false, rejected: false },
          { id: "S4", text: "The standby cost AED 18,000.", facts: ["F3"], unsourced: true, from_comments: true, rejected: false },
        ],
      }],
    },
    facts: {
      F1: { key: "F1", statement: "Gearbox failed on 9 December", quote: "slewing gearbox failed on 9 December", source: "record", rejected: false, internal: false, record: { id: "i1", title: "TC-1 gearbox", event_id: "e1" } },
      F2: { key: "F2", statement: "Two crews on standby", quote: "Two lifting crews were on standby for 3 days", source: "record", rejected: false, internal: true, record: { id: "i2", title: "TC-1 standby", event_id: "e1" } },
      F3: { key: "F3", statement: "Standby cost AED 18,000", quote: "AED 18,000", source: "comment", rejected: false, internal: true },
    },
    comments: [{ id: "c1", text: "The standby cost was AED 18,000.", upload_name: "", used: true }],
    can_redraft: false,
    stronger: {},
    publications: [],
    ...changes,
  };
}
