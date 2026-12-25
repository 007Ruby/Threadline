"""What each kind of document should contain. Applied automatically; the author never picks a "skill"."""
from assistant.prompts import SCL_GUIDANCE

NOTICE = """Draft a notice of claim about the event, from the contractor to the Engineer.
- Keep it short and precise. Say what happened and the date the contractor became aware of it, from the records.
- Say the contractor considers it may be entitled to an extension of time and/or additional payment. Never state an
  amount, a number of days or any other quantity.
- Name the clause that requires the notice, and the clause that may give entitlement, by their numbers as the
  contract passages give them. Never name a clause that isn't in the passages.
- Don't argue entitlement, set out a chronology, or describe effects in detail: that belongs in the detailed claim.
- State that this notice is given under the named clause, and that further particulars will follow."""

CLAIM = """Draft a fully detailed claim about the event, from the contractor to the Engineer. Notice is a separate
document, so never write a notice here.
- Sections: summary of what is claimed; facts, as a dated chronology; contractual entitlement; notices given and
  when; cause and effect, shown from the records; quantum, by cost heading.
- Entitlement: for each clause the claim relies on, name it by its number as the contract passages give it. Read
  from that passage what the contractor must show to be entitled (each condition or test it sets) and argue each one
  with the facts on file. Work from the project's own passages, never from memory of a standard form.
- If a condition can't be argued from what's on file, don't argue it weakly and don't invent support: leave it out
  of the claim and say in advice what is missing.
- Never invent a figure, date, reference or name. Avoid a global claim: tie each head of claim to its own records.
- If particulars are still outstanding, such as quantum or a delay analysis, end with one short sentence saying
  further particulars will follow, and list what is outstanding in advice. Say nothing else about missing material.

The guidance below is for judging what the claim needs. Recommendations it leads to, such as records to keep or an
analysis to run, go in advice, never in the claim.

""" + SCL_GUIDANCE

RFI = """Draft a request for information from the contractor to the Engineer about the event.
- A short background, then numbered questions. Keep each question specific and answerable.
- Reference the drawings, specifications, instructions or letters each question concerns.
- Say why each answer is needed and what work it affects.
- Ask for a reply by a date only if the records support one, and note that a late reply may delay the works.
- Name contract clauses by their number as the contract passages give them."""

RESPONSE = """Draft a reply to the email being answered, from the person it was sent to (or, for an email they sent,
a follow-up from them).
- Answer what the email asks or says, point by point, in a professional, measured tone.
- Refer to earlier correspondence by date and subject where it helps.
- If it chases something nobody answered, it's a follow-up: state what is outstanding and any contract period that
  has passed or is running, and ask for a specific response.
- Reserve the contractor's rights where the contract makes that matter, without being hostile.
- Keep it as short as the email allows. Never commit the contractor to a cost, a date or an admission the records
  don't support."""

# Added to the claim instructions for a claim that isn't the first, detailed one.
CLAIM_STAGES = {
    "interim": """
This is an interim claim: the event's effects are continuing. Update the detailed claim with the period since the
previous claim: what happened, the further delay and cost shown by the records, and the accumulated total so far.
Say the effects continue and that further interim claims will follow.""",
    "final": """
This is the final claim: the event's effects have ended. Set out the full and final account of the claim from start to
end, with the total delay and cost shown by the records, and say the effects have ended.""",
}

REQUIRED = """
- Each record listed in <must_include> was chosen by the author: cite every one of them at least once, where its
  words support what the sentence says."""

BY_KIND = {"notice": NOTICE, "claim": CLAIM, "rfi": RFI, "response": RESPONSE}
