"""Every way things can go on an event, and what Threadline suggests for each.

This is the list the practice projects and the tests are held to: each path has an example to try, and no suggestion or
step exists without a path here (core/test_practice_paths.py). "ai" reads the emails, "code" works it out from what's
recorded, and either way a person decides. Threadline never suggests suspending work or ending the contract.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Path:
    when: str
    suggests: str
    by: str  # "ai", "code", or "both" when code notices it with the AI off.
    shows: str  # What the app shows, as core/test_practice_paths.py names it.


GROUPS = {
    "An email arrives": [
        Path("It tells you to change the work, in writing", "A new variation, with its name, number and date", "ai", "inbox:new_event:variation:written"),
        Path("They ask you for a proposal before deciding on a change", "A new variation, with the proposal to send", "ai", "inbox:new_event:variation:asked"),
        Path("You tell them something is a change, and nobody has said so", "A new variation, waiting for whether they accept it", "ai", "inbox:new_event:variation:noticed"),
        Path("It says you were told to change something verbally", "A new variation marked as told verbally", "ai", "inbox:new_event:variation:verbal"),
        Path("You can't get in", "A new access delay", "ai", "inbox:new_event:access_delay"),
        Path("A drawing is missing, or doesn't match the specification", "A new information delay", "ai", "inbox:new_event:information_delay"),
        Path("Something unexpected was found on site", "A new site conditions event", "ai", "inbox:new_event:site_conditions"),
        Path("Something else went wrong", "A new event of type Other, with a name for it", "ai", "inbox:new_event:other"),
        Path("A new problem, but the email doesn't show the cause", "A new event with the cause left for you to pick", "ai", "inbox:new_event:unclear"),
    ],
    "The AI can't or shouldn't read an email": [
        Path("An email seems to be written to the AI", "Read it yourself first. The AI waits until you say it's fine", "code", "step:held"),
        Path("The AI service is down when an email arrives", "Say so on the event, try again by itself, and let you try again", "code", "step:ai_failed"),
    ],
    "Starting an event": [
        Path("You can't get in", "Tell the Engineer what's blocked and since when", "code", "step:first:access_delay"),
        Path("Information is missing or doesn't match", "Ask the Engineer with an RFI", "code", "step:first:information_delay"),
        Path("You found something on site", "Tell the Engineer, and ask what to do", "code", "step:first:site_conditions"),
        Path("A change you were told about verbally", "Get the instruction in writing", "code", "step:instruction"),
        Path("A change you were told about in writing", "Send your price and time", "code", "step:price"),
        Path("Any of the four named causes", "Protect your right to claim, counted from the day you became aware", "code", "step:protect"),
        Path("A record shows lost time or extra cost", "Give notice, quoting the email and both clauses", "ai", "card:notice_needed"),
        Path("An instruction or drawing is unclear", "Ask the Engineer with an RFI", "ai", "card:rfi_needed"),
        Path("Your contract's notice period isn't confirmed", "Check what your contract says", "code", "step:contract_date"),
    ],
    "The contract changes": [
        Path("A signed amendment to the contract arrives", "Add it to the contract, for a manager to check", "ai", "card:amendment"),
    ],
    "The cause changes": [
        Path("An answer or a site find turns into a change to the work", "Change the type to Variation, keeping every record", "ai", "card:type_change:variation"),
        Path("An event's name reads like a change", "Say it's a variation", "code", "step:is_variation"),
        Path("An event is really a monthly payment", "Move it to Payments", "code", "step:is_payment"),
    ],
    "You sent something": [
        Path("Your notice", "Mark it as sent", "both", "card:mark_sent:notice"),
        Path("Your RFI", "Mark it as sent", "ai", "card:mark_sent:rfi"),
        Path("Your letter confirming a verbal instruction", "Mark it as sent", "ai", "card:mark_sent:confirmation"),
        Path("Your price and time", "Check the figures and record it", "both", "card:variation_priced"),
        Path("Your fully detailed claim", "Mark it as sent", "ai", "card:mark_sent:claim"),
        Path("An update to a claim while the effects continue", "Mark it as sent", "ai", "card:mark_sent:interim_claim"),
        Path("Your final claim", "Mark it as sent", "ai", "card:mark_sent:final_claim"),
    ],
    "The Engineer answers a variation": [
        Path("A written instruction arrives after a verbal one", "Mark the instruction as in writing", "ai", "card:in_writing"),
        Path("They agree the price and time", "Record it. The money goes into the next payment and any notice is settled", "both", "card:variation_answered:agreed"),
        Path("They agree less, or none of it", "Record it", "both", "card:variation_answered:less"),
        Path("They say it isn't a variation", "Record it", "ai", "card:variation_answered:not_variation"),
        Path("They say it isn't going ahead", "Record it", "ai", "card:variation_answered:cancelled"),
        Path("They're still discussing price or time", "Record it. Your notice and claim dates keep running", "ai", "card:variation_answered:discussing"),
        Path("They say something none of those cover", "Keep it as a note", "ai", "card:variation_answered:other"),
        Path("They answered, but it isn't clear which way", "You pick the answer, and it says why it's asking", "ai", "card:variation_answered:unclear"),
        Path("They accept it's a change and ask for a proposal", "Record it, then send the proposal", "ai", "card:variation_answered:proposal"),
        Path("They want changes to your proposal", "Record it, then send a changed one", "ai", "card:variation_answered:revise"),
        Path("A variation order arrives", "Record its number, price and days", "ai", "card:variation_answered:order"),
        Path("They change an answer they gave before", "Record the new answer", "ai", "card:variation_answered:changed"),
        Path("You think it's a change, and they haven't said", "Record what they say, or write a follow-up", "code", "step:accepted"),
        Path("They agreed, but sent no variation order", "Ask for the order, as the contract doesn't change without one", "code", "step:order"),
        Path("They haven't answered yet", "Write a follow-up, or be reminded", "code", "step:reply"),
        Path("They agreed less", "Claim the rest, send a new price or accept", "code", "step:difference"),
        Path("They said it isn't a variation", "Claim it, keep talking or accept", "code", "step:not_variation"),
        Path("It isn't going ahead", "Say whether it already cost you time or money", "code", "step:cancelled"),
        Path("The money is agreed", "Include it in an IPA", "code", "step:in_payments"),
    ],
    "Questions and answers": [
        Path("An RFI is under way", "Send your RFI", "code", "step:write:rfi"),
        Path("An RFI hasn't been answered", "Write a follow-up, or be reminded", "code", "step:answer"),
        Path("An email answers your RFI", "Mark it as answered", "ai", "card:rfi_answered"),
        Path("The answer came late", "Give notice for the lateness", "ai", "card:late_answer_notice"),
    ],
    "Notice and claim": [
        Path("A notice is under way", "Send your notice", "code", "step:write:notice"),
        Path("The date you became aware was only a guess", "Confirm or change it", "code", "step:aware"),
        Path("An email shows a date Threadline holds is wrong", "Update the date", "ai", "card:out_of_date"),
        Path("The notice has gone out", "Say whether you want to claim", "code", "step:want_claim"),
        Path("You're claiming", "Send the fully detailed claim, then updates, then the final claim", "code", "step:write:claim"),
        Path("The effects have ended, such as access given or a drawing received", "Record the end date", "ai", "card:effects_ended"),
        Path("They ask for more on your claim", "Write a reply", "ai", "card:details_asked"),
        Path("They haven't replied to your claim", "Write a follow-up, or be reminded", "code", "step:outcome"),
        Path("They reject the claim, or part of it", "Record it", "both", "card:claim_rejected"),
        Path("The claim is agreed or dropped", "Settle it", "ai", "card:settled_check:claim_agreed"),
    ],
    "A rejected claim and a dispute": [
        Path("Your claim was rejected", "Keep talking, dispute it or accept it", "code", "step:rejected"),
        Path("You challenged the rejection", "Mark the claim as in dispute", "ai", "card:in_dispute"),
        Path("It's in dispute", "Nothing, until someone records how it ended", "code", "step:in_dispute"),
        Path("The dispute was settled", "Record it, with what was agreed", "ai", "card:settled_check:dispute_settled"),
    ],
    "A month's payment": [
        Path("The month's work is done", "Send the IPA, with what else belongs in it and what doesn't", "code", "pay:statement"),
        Path("An email looks like your IPA", "Check the figures and record it", "code", "pay:card:statement_sent"),
        Path("A claim was agreed", "Include its money in the IPA", "code", "pay:agreed"),
        Path("A variation was agreed", "Include its money in the IPA once the work is done", "code", "pay:variation"),
        Path("Only part of a variation's money was in an earlier IPA", "Include more of it, or the rest", "code", "pay:variation:part"),
        Path("An earlier month was paid late, and your contract allows interest", "Ask for the interest in the IPA", "code", "pay:interest"),
        Path("The IPC hasn't come", "Follow up on it, put the work in your next IPA, or claim what the delay cost you", "code", "pay:ipc"),
        Path("An email looks like the IPC", "Check the figures and record it", "code", "pay:card:ipc_received"),
        Path("Less was certified, and nobody has said why", "Say what was left out", "code", "pay:unexplained"),
        Path("The Engineer left work out", "Ask why, add it to the next IPA, claim it or accept it", "code", "pay:refused"),
        Path("It's certified with no tax invoice", "Send the tax invoice", "code", "pay:invoice"),
        Path("The Employer paid late, paid part, or hasn't paid", "Ask for the overdue payment, or claim what the delay cost you", "code", "pay:money"),
        Path("An email says money was paid", "Check the amount and record it", "code", "pay:card:payment_received"),
        Path("All the money is in", "Close the payment", "code", "pay:paid"),
        Path("A notice of suspension or termination you sent", "Say whether the Employer fixed the problem", "code", "pay:fixed"),
    ],
    "Finishing": [
        Path("Everything is settled, or its effects ended with nothing open", "Close the event", "code", "step:close"),
        Path("Something new happens after it was closed", "Reopen the event", "ai", "card:reopen_event"),
        Path("A due date you added yourself comes up", "Mark it as done", "code", "step:due"),
    ],
}
PATHS = [path for group in GROUPS.values() for path in group]
