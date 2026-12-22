"""What each kind of document should contain. Applied automatically; the author never picks a "skill"."""
from assistant.prompts import SCL_GUIDANCE

CLAIM = """Draft a claim about the event, from the contractor to the Engineer.
- If no notice of claim has been given yet, write a formal notice of claim: describe the event and the date the
  contractor became aware of it, name the clauses that give entitlement and the notice clause, and reserve the
  contractor's rights to time and money without quantifying them.
- If notice has been given, write a fully detailed claim with these sections: summary of what is claimed; facts,
  as a dated chronology; contractual entitlement; notices given and whether they met the contract's periods; cause
  and effect, including what delay analysis is needed; quantum, by cost heading.
- Never invent a figure, date, reference or name. Where one is needed and nothing supports it, write the sentence
  without inventing it and cite no fact, so it shows as unsourced for the author to complete.
- Avoid a global claim: tie each head of claim to its own records.

""" + SCL_GUIDANCE

RFI = """Draft a request for information from the contractor to the Engineer about the event.
- A short background, then numbered questions. Keep each question specific and answerable.
- Reference the drawings, specifications, instructions or letters each question concerns.
- Say why each answer is needed and what work it affects.
- Ask for a reply by a date only if the records support one, and note that a late reply may delay the works."""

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
