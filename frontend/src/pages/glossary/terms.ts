/** What each term means, in words for someone who has never run a contract. Never about this contract: that's Why?'s job. */
export const TERMS = {
  statement: { ask: "What's a monthly statement?", means: "Your application for payment: the work you did that month and how much you're asking for." },
  ipc: { ask: "What's an IPC?", means: "An Interim Payment Certificate. The Engineer checks your statement and certifies how much the Employer must pay for that month. It can be less than you asked for." },
  certified: { ask: "What does certified mean?", means: "The amount the Engineer agrees the Employer must pay you. It's written on the IPC, usually before VAT." },
  refused: { ask: "What does refused mean?", means: "Work you asked to be paid for that the Engineer left out of the IPC. You can ask again with better records, claim it or accept it." },
  retention: { ask: "What's retention?", means: "Part of each payment the Employer holds back, and releases later in the project. It's normal, so there's nothing to chase yet." },
  advance_recovery: { ask: "What's advance payment recovery?", means: "The Employer paid you an advance at the start of the job, and takes some of it back from each payment until it's repaid." },
  tax_invoice: { ask: "What's the tax invoice for?", means: "The VAT invoice you send once an amount is certified. The Employer may not pay without it, and its total is what they owe." },
  payment: { ask: "When does the Employer have to pay?", means: "The Employer pays the certified amount. The Engineer certifies it but doesn't pay it, so chase the Employer if it's late." },
  notice: { ask: "What's a notice?", means: "A short letter saying something has happened that may give you more time or money. It protects your right to claim, and doesn't commit you to claiming." },
  claim: { ask: "What's a claim?", means: "Your full case for more time or money: what happened, the clause that entitles you, and the records that prove it." },
  interim_claim: { ask: "What's an interim claim?", means: "An update to your claim, while the problem is still costing you time or money." },
  final_claim: { ask: "What's a final claim?", means: "The last version of your claim, with all the time and cost, once the problem has stopped affecting you." },
  reply: { ask: "What is the Engineer's reply?", means: "The Engineer agrees with your claim, rejects it, or asks for more details." },
  aware: { ask: "Why does this date matter?", means: "It's the day you knew about the problem, or should have known. The time for giving notice is counted from it." },
  effects_ended: { ask: "What does this mean?", means: "The day the problem stopped delaying you or costing you money. That can be later than the day it was fixed." },
  rfi: { ask: "What's an RFI?", means: "A Request for Information: a question to the Engineer about something unclear or missing, such as a drawing." },
  variation: { ask: "What's a variation?", means: "A change to the work you agreed to do, instructed by the Engineer. You ask for the extra cost and time it brings." },
  verbal: { ask: "Why does it need to be in writing?", means: "Without a written instruction, it's hard to show you were told to make the change, and you may not be paid for it." },
  price: { ask: "What goes in this?", means: "What the change will cost and how many extra days it needs, with how you worked them out." },
  answer: { ask: "What can the Engineer answer?", means: "They can agree your price and time, give their own figures, or say it isn't a variation at all." },
  dispute: { ask: "What's a dispute?", means: "A formal way to disagree when the Engineer rejects your claim. Each contract has its own steps, and someone else usually decides." },
  dispute_decision: { ask: "Who decides a dispute?", means: "Whoever the contract names, such as a dispute board, an adjudicator or the Engineer. Some contracts skip this and go straight to talks." },
  objection: { ask: "What does objecting do?", means: "It tells the other side you don't accept the decision, so it can go further. In many contracts, staying silent makes the decision final." },
  talks: { ask: "What are settlement talks?", means: "Time for both sides to settle before anyone takes it further. Settling is usually quicker and cheaper." },
  arbitration: { ask: "What's arbitration?", means: "A private process where an arbitrator, instead of a court, makes a final decision. It's slow and costly, so get legal advice first." },
  suspension: { ask: "What's a notice of suspension?", means: "A warning that you'll stop or slow the work if you still aren't paid when its notice period ends. Stopping without the right to can put you in breach, so get advice first." },
  termination: { ask: "What's a notice of termination?", means: "A warning that you'll end the contract if the problem isn't put right in time. It's the last step, so get legal advice before you send one." },
} satisfies Record<string, { ask: string; means: string }>;

export type TermName = keyof typeof TERMS;

/** The term behind each contract date, for the Contract dates page. */
export const TERM_FOR_RULE: Partial<Record<string, TermName>> = {
  notice: "notice", detailed_claim: "claim", interim_claims: "interim_claim", final_claim: "final_claim", engineer_reply: "reply",
  rfi_reply: "rfi", monthly_statement: "statement", ipc: "ipc", tax_invoice: "tax_invoice", payment: "payment",
  verbal_confirmation: "verbal", variation_price: "price", variation_reply: "answer", dispute_raise: "dispute", dispute_decision: "dispute_decision", dispute_objection: "objection", dispute_talks: "talks", suspension_notice: "suspension", termination_notice: "termination",
};

const FOR_DOCUMENT: Partial<Record<string, TermName>> = { notice: "notice", claim: "claim", interim_claim: "interim_claim", final_claim: "final_claim", rfi: "rfi", suspension: "suspension", termination: "termination" };
const FOR_CARD: Partial<Record<string, TermName>> = {
  notice_needed: "notice", late_answer_notice: "notice", rfi_needed: "rfi", rfi_answered: "rfi", effects_ended: "effects_ended",
  statement_sent: "statement", ipc_received: "ipc", payment_received: "payment", variation_priced: "price", variation_answered: "answer", claim_rejected: "dispute",
  in_writing: "verbal", dispute_step: "dispute", details_asked: "claim", type_change: "variation",
};
const FOR_STEP: Partial<Record<string, TermName>> = {
  want_claim: "claim", outcome: "reply", answer: "rfi", aware: "aware", statement: "statement", ipc: "ipc", invoice: "tax_invoice", money: "payment",
  refused: "refused", unexplained: "certified",
  rejected: "dispute", instruction: "verbal", price: "price", reply: "answer", protect: "notice", not_variation: "variation", cancelled: "claim", is_variation: "variation", variation: "variation",
};

/** The term a step or suggestion most needs explained, if it has one. */
export function termFor(step: { kind: string; document?: string | null | undefined; subject?: string | undefined; can_end_effects?: boolean | undefined }): TermName | undefined {
  if (step.kind !== "write") return FOR_STEP[step.kind];
  if (step.document === "claim") return step.can_end_effects ? "interim_claim" : step.subject === "Final claim" ? "final_claim" : "claim";
  return FOR_DOCUMENT[step.document ?? ""];
}

export const termForCard = (card: { type: string; document?: string | null | undefined }): TermName | undefined => FOR_CARD[card.type] ?? FOR_DOCUMENT[card.document ?? ""];


/** The term a row on a list needs explained: a step, or a suggestion waiting for an answer. */
export function termForRow(row: { kind?: string | undefined; card_type?: string | null | undefined; document?: string | null | undefined; subject?: string | undefined; can_end_effects?: boolean | undefined }): TermName | undefined {
  if (row.card_type) return termForCard({ type: row.card_type, document: row.document });
  return row.kind ? termFor({ ...row, kind: row.kind }) : undefined;
}
