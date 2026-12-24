"""What each kind of document should contain. Applied automatically; the author never picks a "skill"."""
from assistant.prompts import SCL_GUIDANCE

CLAIM = """Draft a claim about the event, from the contractor to the Engineer.
- If no notice of claim has been given yet, write a formal notice of claim: describe the event and the date the
  contractor became aware of it, name the clauses that give entitlement and the notice clause, and reserve the
  contractor's rights to time and money without quantifying them.
- If notice has been given, write a fully detailed claim with these sections: summary of what is claimed; facts,
  as a dated chronology; contractual entitlement; notices given and when; cause and effect, shown from the records;
  quantum, by cost heading.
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

BY_KIND = {"claim": CLAIM, "rfi": RFI, "response": RESPONSE}
