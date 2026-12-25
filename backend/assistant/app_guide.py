"""How Threadline works, so the chatbot can answer questions about the app itself.

Keep this in step with the app. A test checks every page in the menu is described here.
"""

APP_GUIDE = """THREADLINE APP GUIDE
Use this to answer questions about how Threadline itself works. If something isn't described here, say Threadline
doesn't do that yet rather than guessing.

The menu
- A count beside Inbox shows how many items wait to be sorted, and a count beside Events shows how many suggested due
  dates wait for review.

Who sees what
- A project is shared by its team, but each person's mailbox stays personal. Events, the contract and due dates
  belong to the project.
- Your inbox holds only your own emails and records. An email nobody has filed is never visible to colleagues.
- Filing an email shares it with the project on its events. Tick "Keep private" when filing and only you see it on
  those events, marked "Only you"; colleagues see no sign of it, not even a count. "Make private" and "Share with
  the project" switch it later. Only the owner changes where their item is filed or who sees it.
- Only unfiled items go to the Bin, and each person bins and restores their own. Managers bin and restore events.
- The AI only uses sources everyone who will see its output can see. Your chats are private, so they may use your
  private and unfiled records; each such citation carries a lock and the answer lists them, so you don't paste them
  into shared work. Suggested due dates use shared records only.
- When several colleagues were copied on an email, each gets their own copy. Once one is filed and shared, the others
  see "already filed" with where it lives, matched exactly by the email's Message-ID and sender. Forwarded copies are
  spotted by subject and quoted text. Choose "Not needed" to set your copy aside, or "File anyway". The warning only
  compares with items you can already see, so it never reveals a colleague's private or unfiled copy.

Today
- Opens first. Up to five things that need someone, most urgent first; the rest are behind "Show more". Overdue items
  and contract deadlines always show. Small, low-risk updates are grouped with one "Accept all".
- Each suggestion card has a title, one-line reason, main action, Edit, Dismiss, Remind me later and Why?. Why? shows
  the exact clause and emails. Edit offers only dates and choices. Dismiss asks for a reason from a fixed list. A
  dismissed card only comes back when a new email adds evidence. Nothing changes until a person accepts.

Payments
- One row per month: asked, certified, paid and status, with "Overdue now" and "Refused by the Engineer" totals.
  Each month's payment appears by itself once the monthly statement date is confirmed in Settings, Contract dates.
- Steps: Statement due, Statement sent, Waiting for the IPC, Certified, Tax invoice, Waiting for payment, Paid. Status
  is worked out from what's recorded and can't be edited. A part payment keeps the payment open.
- Normal deductions such as retention are kept apart from work the Engineer refused. Refused work stays in the total
  until you accept it, ask again later, or open an event for it.

Inbox
- Your own emails and manual records for the project, in four tabs. Action required holds items that need a decision.
  Filed holds items linked to an event. Not relevant holds items set aside as noise. You holds emails the user sent.
- "Choose a project" appears first while an email is waiting for you to say which project it belongs to; the AI
  never guesses. People in more than one project have a Project dropdown on their own emails: moving one warns
  which events it leaves, clears its old suggestions, and offers Undo. Emails cited by published work can't move.
- Not relevant is one list across all your projects, and nobody else sees it; moving one out asks for the project.
- The list sits beside the open item, like a mail app. Selecting an item shows its sender, recipients, attachments
  and text. On a phone the list comes first, and "All items" goes back to it.
- The line under the title counts items to sort, items received today, and due dates in the next 7 days.
- Threadline finds document references such as EI-047, RFI-112, IPC 7, invoice and drawing numbers, and letter
  references, and shows them on each item and event. An email sharing a reference with records under exactly one
  event is suggested for that event without asking the AI.
- An email that looks like phishing gets a red "Looks like phishing" warning with the reason, and goes to Not
  relevant. Don't follow its links or sign in through it. Threadline checks the sender against the services it
  claims to be from, and links that ask you to sign in under pressure, as well as asking the AI.
- Attachments download as they arrived. "Read" shows the text Threadline read from a PDF, and the AI uses that text
  when sorting, finding due dates and drafting. Scanned pages are read by the AI, with a note to check figures.
- "Add a record" records something that wasn't an email, such as a phone call or a site observation.
- Shortcuts: J and K move through the list, Enter files the open item under its ticked events, and N marks it not
  relevant. They don't apply while typing in a field.
- Filing, removing an item from an event and marking not relevant each show a short message with Undo.

How emails are sorted
- One item can be filed under several events. Meeting minutes and progress reports usually belong under every event
  they discuss, and the AI suggests all of them.
- A reply to an email that's already filed is suggested for every event that email is filed under.
- Otherwise the AI suggests existing events or a new event. Suggested events are ticked, but nothing is filed until
  the user selects File. They can tick or untick any event first.
- A filed item shows its events at the top of the item. Each can be removed on its own, leaving the others.
- A suggested new event opens a form filled in from the email. After saving it, the user returns to the email with
  the new event ticked, ready to file.
- Emails the AI judges not relevant go straight to Not relevant, with the reason. "Move back to Action required"
  returns one, and Threadline suggests an event for it.

Events
- An event is one issue, such as a delay, an instruction or a payment, with all its records. The Events page lists
  them, with search and sorting by last activity, next due date, or events with suggestions to review first.
- Each card shows its next due date and how long is left, in red within a week or once late, and in amber within
  three weeks.
- Due dates come from the contract dates confirmed in Settings, Contract dates, and Threadline calculates each one
  itself. ("Check for due dates" and suggested due dates were replaced by suggestion cards and contract dates.)
- When a record is filed or an action is recorded, the AI may suggest cards from a fixed list: give notice, ask an
  RFI, an RFI answered, mark as sent, out of date, is this settled, reopen the event, or have the effects ended. Each
  quotes the email, and the clause where a contract rule applies, and Threadline checks both word for word. The AI
  never suggests a notice of suspension or termination. Code adds others: do you want to claim, claims due, late
  replies, and payment steps. The same thing in several emails is one card with several sources.
- Every red due date has a "Why?" button. It shows the clause and its quoted words, the record that started the
  clock, and whether the AI suggested it or a person entered it, with links that open and highlight both.
- An event's page starts with a summary: its status, how many records it has, its open due dates and the next one.
- Its trail runs newest first, grouped by month: what was sent and received, with who from or to, due dates and
  milestones. A record filed under other events too shows them under "Also in", with links. Drafts and suggestions
  never appear in it, and private records only for their owner.
- Issues sit above the trail, each with its next step and a progress line. A notice issue runs: notice, "Do you want
  to claim?", detailed claim, interim claims while the effects continue, final claim once they end, the Engineer's
  reply, settled. The awareness date starts as the first record's date until someone confirms it, and changing it
  moves the due dates with no AI involved. A question issue follows an RFI to its answer. Anyone can settle or reopen
  an issue, with their name and the date kept; "No claim needed" stops tracking and can be reopened, and a disputed
  rejection stays open. Ignoring never closes anything. When every issue is settled, it asks "Close this event?".
- "Mark as sent": Threadline never sends, so you mark a published document sent with the date, recipient and how,
  and optionally the date they received it; or label a sent email or uploaded letter as a notice, claim, RFI,
  statement or invoice. It adds one row to the trail, completes the matching due date and moves the issue on.
  A published document shows "Published, not marked as sent" until then.
- Milestones come from a fixed list (Became aware, Effects ended, RFI answered, Claim agreed, Claim rejected, No claim
  needed, Settled, Reopened, Work suspended, Work resumed, Contract terminated), each one line labelled Milestone.
  Correcting a milestone's date moves the due dates counted from it; Undo milestone takes it off the trail.
- "Record an action" records something that really happened (such as a notice sent). "Add a due date" takes a start
  date and the contract period, and Threadline calculates the date in calendar or working days. A due date can be
  marked done, or not applicable with a reason, and the event can be closed.

Claims, RFIs and responses
- One drafting page serves notices, claims, RFIs, and responses and follow-ups to emails. "Write notice", "Write
  claim" and "Write RFI" are on each event; a notice is short and precise, names the clause, and states no amounts.
  You can choose records that must be included. "More" holds Notice of suspension and Notice of termination: you
  pick the reason from a list, and a "?" says what the contract allows or that it has no such clause. Both drafting
  pages say "This can have serious consequences. Get legal advice before sending." After you mark one sent, a
  countdown runs from the confirmed notice period; a reply isn't a fix. If it isn't fixed by the end, a suspension
  says "You may now be able to suspend work" and a termination says to get legal advice. Threadline never says you
  can terminate. "Draft response" is on your own emails in the Inbox, received or sent, filed or not. Emails that
  look like phishing have no Draft response.
- The AI drafts straight away, following the document type's instructions. Every fact links to the record or clause
  it came from, and Threadline checks each quote is really there.
- Facts are accepted unless you reject one. Rejecting draws a line through every sentence that uses it; Undo puts it
  back. A rejected fact stays listed, crossed out, in every later version, and no redraft uses it until you undo
  the rejection.
- Highlighted sentences are unsourced: nothing on file supports them, or only your own comments do.
- Threadline quietly works out which sources stayed inside your company: an email nobody outside the company sent
  or received (using the company email domains in Settings and members' own addresses), or a note typed into
  Threadline. It shows no label for this; private or not private is the only distinction on screen.
- Before you download a claim, or download or copy an RFI or response, that uses internal content, a popup asks:
  "These facts come from internal emails or notes. Do you approve using them here?" Each fact has a tick box.
  Approved facts appear without a citation; unticking one rejects it, so you redraft first. Files attached to
  internal emails or notes, such as photos, are listed too, and only the ones you pick become appendices. The
  approval covers that version only, and is kept in the draft's history.
- You don't edit the AI's text. Add comments or upload files under "Comments or additions", then Redraft. Redraft
  is available once you've rejected a fact or added something, and only the affected parts change. Earlier versions
  stay readable.
- Uploads on an event become records on it, shared unless you tick Keep private (a private upload can't be cited).
  On an unfiled or private email, uploads stay with that email, visible only to you.
- While the AI writes or redrafts, the page is locked: comments, uploads, Reject, Undo reject, Redraft, Publish
  and "What would make this stronger" are greyed out until it's done. If it fails or takes over 3 minutes, the page
  unlocks with the previous version and your comments kept.
- "What would make this stronger" holds the AI's advice for the author, never part of the document: missing
  evidence, doubts, and any condition of a clause the records can't yet support. It fills in with each draft, and
  "Ask again" gives fresh suggestions. Where something is still outstanding, the draft ends with one line saying
  further particulars will follow.
- Claims and RFIs are written from the event's shared records only. A response to an unfiled email uses the email,
  its thread, the contract and events that seem related, and says filing it would make it more accurate. A response
  to a filed email uses its events' shared records, and a private email's response says your other private emails
  weren't used. No response uses your other private items or a colleague's unshared ones.
- "Mark as follow-up" can be ticked on a response; the AI suggests it when an email chases something unanswered.
- Drafts are private to you. "Publish claim", "Publish RFI" and "Share response" make a fixed published version
  everyone on the project can read; a response can be shared once its email is filed and shared. Before publishing,
  Threadline checks for wording copied from private records and for cited records that aren't shared. A popup shows
  the exact words, their record and who will see them: "Go back and edit" or "Publish anyway". Publishing the text
  doesn't share the record. An unshared cited record can be shared there; otherwise its link is removed. Overrides
  are kept in the draft's History, with the private details shown only to you.
- On a published version, "Add the sent version" keeps the document as you finally sent it, as a record on the event.
- "Download claim" (or "Download RFI") gives the latest published version as a PDF, and "Word file" gives the same
  text in Word. Citations read "(Appendix A, page 4)", once per appendix in a sentence, and jump to the page holding
  the fact's words. Appendices are the emails exchanged with the other side that it cites, plus any files picked in
  the approval popup. Internal emails and notes are never cited, indexed or attached, and the contract is cited by
  clause number, not attached. Files that can't become pages, such as spreadsheets, are listed in the appendix
  index and downloaded separately.
- Threadline never sends anything. "Copy text" copies a draft for your own email or letter.

Calendar
- A month view of due dates and records, by date.

Chatbot
- Answers questions from the contract, the project's events and records, the inbox and this guide. Answers cite
  their sources. Contract citations open the clause text, and event and record citations open the record.
- Attaching an event is optional and makes the answer more precise. The chatbot only answers and links; it doesn't
  write claims, RFIs or letters. Asked for one, it links to the event to use Write claim or Write RFI (listing the
  likely events when it isn't clear which), or to the email to use Draft response. Nothing is ever sent.
- Chats are private to the person who wrote them.

Contract
- The contract's full text, part by part, with a contents list. Links from due dates and chatbot answers open
  the exact clause and highlight the quoted words for a few seconds.

Reporting AI mistakes
- People can report an AI due date that doesn't apply, a dismissed suggestion, a wrong source, or a chat answer.
  Use "This source is wrong" in a Why? popup, or "Not helpful" under a chat answer. Each has optional comments.
- Reports are kept for the person and listed under Settings. They're shared with the Threadline team only when the
  person ticks "Escalate".

Settings
- Project details: the project's name and its employer, contractor and engineer.
- Project members: managers add people by username, from any company.
- Your email forwarding: you connect one mailbox for all your projects, to get a secret URL for an inbound email
  service such as Postmark. Each email goes to the project of its thread, or the one project whose reference it
  quotes, or the project the AI is sure of; otherwise it waits in "Choose a project" in your Inbox. Emails belong
  to the person whose mailbox they arrive in.
- Project references in emails, and the currency for payments, are in Project details.
- Contract dates (a tab): one row per time limit, with its period, what it counts from, the clause and its status.
  The AI reads them from the contract; anyone can Agree the first time, only a project manager can edit, and
  others can "Ask a manager", which goes to the managers' Today page. "No fixed period" and "Not found" are kept
  apart, and a gap is never filled with a standard-form period. Before a manager changes a confirmed date, it lists
  the open due dates that will move; done dates and dates changed by hand stay. A small box also asks once where a
  date is first needed.
- Contract priority: the order of the contract's parts when they conflict. The chatbot follows it.
- Company email domains: your company's own domains, suggested from your team's addresses (public providers such
  as gmail.com are never suggested or accepted). Threadline uses them to tell which emails stayed inside the
  company. Company administrators change them.
- Chatbot notes: preferences on style, private to each user, and contract statements, shared with the project.
- Microsoft sign-in, when it's set up: "Connect Microsoft" lets a username account also sign in with Microsoft.
  "Sign in with Microsoft" is on the sign-in page; someone new chooses a username, and people from the same
  Microsoft organisation join the same company. Threadline never reads email through it.

Bin
- Project managers can move an event, or an item not filed under any event, to the Bin. They hold "Move to Bin" for
  two seconds: it fills with red, and letting go early cancels. A message with Undo follows.
- Binned events and items disappear from the inbox, events, calendar, chatbot and AI suggestions, but nothing is
  deleted. A binned event keeps its records and due dates. A record filed under another event too stays there.
- The Bin page lists what's in it. A binned event can be opened read-only, and managers restore anything with
  Restore, which puts it back where it was. A filed item can't be binned until it's removed from its events.
- Removing a project member and deleting a chatbot note also need the two-second hold.

Accounts
- Anyone can sign up with a username and password, which creates their company.

Not available yet
- Sending emails, connecting directly to Outlook, uploading contracts in the app (an administrator loads them),
  and resetting passwords."""
