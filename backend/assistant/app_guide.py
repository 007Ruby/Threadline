"""How Threadline works, so the chatbot can answer questions about the app itself.

Keep this in step with the app. A test checks every page in the menu is described here.
"""

APP_GUIDE = """THREADLINE APP GUIDE
Use this to answer questions about how Threadline itself works. If something isn't described here, say Threadline
doesn't do that yet rather than guessing.

The menu
- The project you're in is at the top. Choose another there to switch to it, or "New project" to start one: you name it,
  become its manager, and go to its Contract page to upload the contract.
- A manager can delete a project with "Delete project", held for two seconds. It closes for everyone on it, and new emails
  are sorted into the other projects. Its records are kept: a manager restores it from "Deleted projects" in Settings.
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
- Opens first. One link for each event and payment that needs someone, showing its most urgent thing, most urgent
  first. The first five show, and everything late always does; the rest are behind "Show more". Events and payments
  that need nothing, or are only waiting for someone else, aren't listed.
- Low-risk things Threadline noticed are below, under "updates to confirm". Each asks a yes or no question, shows the
  email it's about, and says what yes changes.

What's next
- The pale blue box at the top of every event and payment. It holds the few things needed now, most urgent first, up to
  three with the rest behind "Show more". It's always there, and often says nothing is needed.
- Each has one main button, such as "Write the claim" (or "Continue the claim" once you have a draft), and quieter
  ones: "Why?" shows the clause, the record that started the clock and how the date was counted, each with a link;
  "Change date" sets the date by hand, with a way back to the counted one; "Not needed" dismisses it, with Undo.
- A suggestion shows the email it's about, with a link to it and its own words. "With the Engineer" or "With the Employer"
  marks something that isn't your turn: the Engineer certifies and answers, and the Employer pays.
- Steps and due dates are worked out from what's been sent and the confirmed contract dates, with no AI. The AI adds
  suggestions from a fixed list. Starting: give notice, ask an RFI, the event's type has changed. Something the user sent:
  their notice, RFI, price, confirmation, claim or an update to it. Something they received: an answer to an RFI, the
  Engineer's answer on a change, an instruction now in writing, a claim rejected, more asked for on a claim, or a claim now in
  moving on. Finishing: effects ended, a claim settled, reopen the event. It also says when a date Threadline holds is wrong.
  Each quotes the email, and the clause where a contract rule applies, and Threadline checks both word for word. The same
  thing in several emails is one suggestion with several sources. The AI never suggests a notice of suspension or termination.
- A suggestion that doesn't fit what's recorded is dropped, so an answer that's already recorded isn't asked about again.
- "Give notice" is suggested only when the Employer, the Engineer or something outside anyone's control caused the
  problem, and a clause may give more time or money for it. "Why?" shows both. The contractor's own plant, staff,
  suppliers and subcontractors are its own risk, so they never lead to one; "Notice" is still there to write by hand.
- "Remind me later" puts a suggestion off, unless it's tied to a deadline. Saying "Not needed" to one asks for a reason
  from a fixed list, and it only comes back when a new email adds evidence. Nothing changes until a person accepts.
- "Is this your notice?" appears when an email you sent looks like the notice but nobody has marked it as sent.

Question marks and Why?
- A question mark says what the word beside it means, and never says anything about the user's contract. Each word has
  one per page, the first time it appears.
- Each item in What's next shows its one or two main buttons, or every answer when it's a real choice. "Why?" is in the
  item's top corner. "More" opens the rest, such as "Remind me", "Change date" and "Not needed", each with a line on what it does.
- "Why?" explains one date or suggestion: the clause or who set it, what started the clock, and how it was counted,
  always with links to open. It's the same on events, payments and the Calendar.

Following up
- Anything you've sent that needs a reply (an RFI, a claim, an IPA or a tax invoice) can be chased at any time in
  What's next, deadline or not. It says how long ago it went out. "Write a follow-up" replies to your own email, or
  gives you a short message to copy when there isn't one. "Remind me" brings it to Today from the day you pick, for
  everyone on the project. "Late" is only ever used when a real due date has passed.

Checks
- Threadline points out what looks wrong before saving, and never blocks: "Check this first" lists it, "Go back" saves
  nothing, and "Carry on" saves it and keeps that in the history. It asks about dates in the future or out of order,
  amounts that are more than expected or not in the email, the same money recorded twice, and closing an event while a
  contract date is still running, which needs a reason.
- "Check first" on a suggestion means its email is from someone new, from your own company, or seems to change the
  contract's terms. An order can't change the terms. Only a signed amendment can, added on the Contract page.
- An email that seems to be written to an AI is held. The AI doesn't read it until someone presses "I've read it, carry on".
- Before a draft is published, "Check before you publish" lists figures with no source, wording that may take the blame
  or give up a right, and a notice that names no clause. It can still be published.
- An answer in this chat says "Not written in your records" under any figure that isn't in what it was given.
- In Contract, Project details, "AI checks" counts the AI's answers that failed a check in the last 30 days. Contract dates shows "Check
  this" with the closest clauses when the AI couldn't find one, or when a higher-ranked part says something else.
- When the AI didn't answer, the event says so. Threadline tries again by itself a few times, and "Try again" does it now.

Payments
- A payment is one month's work. The list opens with what's overdue and what's been "Refused by the Engineer", then
  What's next, then every month with the amounts asked for, certified and received,
  and how early or late it was certified and paid, with the exact dates. "Payment health" above What's next opens the
  averages and a graph of every month against its deadline; something still late counts up to today. Each new
  month appears by itself after the first, whether or not the contract gives a day for the IPA; "Add" adds the
  first one, or an earlier one.
- Each payment has its own page: how far it's got (IPA sent, Certified, Tax invoice, Paid), What's next, and
  what's happened. Its emails belong to the payment itself, not to an event: file them under
  the payment in the Inbox.
- Due dates count from whatever the contract says, often the day the Engineer received the IPA. If that was
  later than the day it was sent, "Change when the IPA was received" (under "More") records it.
- When an email looks like an IPA, an IPC or money received, "Check and record it" opens a form filled in from the
  email. Nothing is recorded until the person saves it, and an amount the email doesn't clearly say is left blank.
  An IPC is matched to its month by its number.
- If less was certified than was asked for and the deductions don't explain it, What's next asks why.
- The tax invoice has a number and a total with VAT, and that total is what the Employer owes.
- Figures are with what recorded them, under What's happened. Open the IPA, "Certified", the tax invoice or the
  money received to see its figures, and "Change" corrects them. A closed payment has "Reopen payment".
- Money agreed on a claim is suggested for the next IPA, until the person says "It's in this IPA".
- A part payment keeps the payment open. Deductions such as retention are kept apart from work the Engineer refused.
- The month's application is called an IPA (interim payment application); some contracts call it a Statement. "Send the
  IPA" lists what belongs in it: work an earlier IPC left out, a month the Engineer never certified, variation orders,
  agreed claims, and interest on a late payment if the contract allows it. Each amount is as its own record gives it.
  Threadline doesn't add up or calculate the IPA.
- Money that's certified but overdue is never added to another IPA, as the Employer already owes it. "Ask for overdue
  payment" writes to them. "Start a claim" is there when a late IPC or payment cost time or money.
- For refused work, "Ask why" writes to the Engineer, and it can be added to the next IPA, claimed or accepted. "Claim it" opens an event linked to the payment,
  with its records already in it and a notice as the next step. The event says "Came from the October 2026 payment", and
  the payment links to the event.
- Any other notice or claim is on an event, never on a payment, so it always has its next steps and due dates.
- "Notice of suspension" and "Notice of termination" are always on a payment, under "If you aren't paid", and only
  there. They're never suggested. Picking one shows where this payment stands, the notice the contract asks for, or that
  it has no such clause, with a link, and that the clause can set other conditions first. Both drafting pages say "Legal advice recommended before you send this." After you
  mark one sent, a countdown runs from the confirmed notice period; a reply isn't a fix. If it isn't fixed by the end, a
  suspension says "You may now be able to suspend work" and a termination says to get legal advice. Threadline never says you
  can terminate.

Events and their types
- An event is anything that goes wrong or changes on the job. Each has one type, for what caused it: Variation, Access delay,
  Information delay, Site conditions, or Other with a name of the user's own. The chips above the list filter by type, and a
  variation's row says where it's at, such as "Not agreed".
- "Type" at the top of an event changes it. Every record stays. When a later email changes the cause, the AI asks first.
- "New event" asks what caused it and when the contractor became aware. When it comes from an email the AI fills these in,
  with the words that show the cause. When the email doesn't make the cause clear, it's left for the user to pick.
- An event of the first four types starts with its first step (tell the Engineer, or ask with an RFI) and "Protect your right to"
  claim. That notice counts from the day the contractor became aware, uses only this contract's own period, and doesn't wait
  for anyone's answer. "Change when you became aware" corrects the day. Either step can be turned down with "Not needed",
  and "Ask me again" brings it back. An event of type Other gets a notice suggestion only when a record shows lost time or cost.

A change to the work
- A variation is an event like any other, for one change to the work, such as EI-044. Its price, the Engineer's answer, its
  notice, its claim and any dispute are all on that event, so there's one trail from the instruction to the money.
- "Change details" corrects its name, its number and when the contractor was told. "Or write your own" has Price and time too.
- One that was only said out loud shows "Get this instruction in writing". Threadline can write a confirmation of what
  was said, or "It's in writing now" says one arrived.
- "Send your price and time" writes it, or records one already sent. The Engineer's answer is recorded with "They've
  answered". When an email looks like the price or the answer, "Check and record it" opens a form filled in from it.
- "New event" asks how a variation began: you were told to make a change, you think it's a change and nobody has said so, or they
  asked for a proposal. If you think it's a change, the notice goes first, then "Do they accept it's a variation?".
- Before a price goes out they can say: not a variation; not going ahead; send a proposal; a variation order, straight away; still
  discussing; or something else. After it, they can also agree, agree less or ask for changes to the proposal.
- While they want a proposal, every step says "No variation order yet. Starting before it arrives may risk time or money.", until an order is recorded.
- A variation order has its own number, and can't be recorded on two events. With a price it's also their answer. Without one, the work can
  start and its price is still to be agreed. If they agree but send no order, "Ask for the variation order" shows,
  because only an order changes the contract.
- Until the Engineer agrees, "Protect your right to" the extra days suggests a notice, counted from the day the
  contractor was told. "Not needed" turns it down.
- "They've answered" offers everything the Engineer can say, and each says what follows. Agreed: the money goes into the next
  payment. Not a variation: claim it, keep talking or accept. Not going ahead: the app asks whether it already
  cost time or money, and that can be claimed. Still discussing, or something else: it stays open and no dates change.
- If the Engineer agrees less, the contractor can claim the rest, send a new price or accept their answer. Agreeing settles the
  notice, and taking the answer back opens it again.
- Money the Engineer agreed can be paid even while the rest is claimed. Once the work is done, the next IPA asks whether to include it, until the person says "It's in this IPA".
  "Only part of it" is for work that's partly done: that IPA stops asking, and the next one asks about the rest. Threadline
  records which IPA it was in, not how much.
- Due dates come only from the confirmed contract dates. Where the contract gives no number of days, it says so.
- To correct a price or an answer, open its row under What's happened and choose "Change".
- A manager is asked about an event that reads like a change, and can say it's a variation. Nothing on it moves.

Inbox
- Your own emails and manual records for the project, in four tabs. Action required holds items that need a decision.
  Filed holds items filed under an event or payment. Not relevant holds items set aside as noise. You holds emails the user sent.
- "Choose a project" appears first while an email is waiting for you to say which project it belongs to; the AI
  never guesses. Noise and phishing skip it and go to Not relevant, and you can mark one Not relevant there too. People in more than one project have a Project dropdown on their own emails: moving one warns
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
- IPAs, IPCs and remittances are suggested for that month's payment rather than an event. An email can be filed
  under events and payments together.
- An email that tells the contractor to change the work is suggested as a new event of type Variation, which the person can
  change. One that quotes a variation's number is suggested for that variation.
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
- An event is one issue, such as a delay or an instruction, with all its records. A monthly payment isn't an event; it's in
  Payments. The Events page lists them, with search and sorting by last activity, next due date, or events with
  suggestions to review first.
- Each row shows its next due date and how long is left, in red within a week or once late, and in amber within
  three weeks.
- An event's page has "Close event" and "Move to Bin" at the top, then What's next, then "Or write your own" with
  Notice, Claim and RFI, then what's happened.
- Events don't all go the same way, so there's no fixed track. After a notice is sent, What's next asks "Do you want to
  claim?". A claim then leads to interim claims while the effects continue, a final claim once they end, and the
  Engineer's reply. It also asks "Did you become aware on" the date of the first record; changing that date moves the
  due dates counted from it. "Not needed" settles a step and can be undone or reopened, with the person's name and
  the date kept. When everything is settled, it asks "Close this event?".
- When the Engineer replies to a claim, "They've replied" records the days and amount they agreed, in full or in part, or
  that they rejected it. An email that turns the claim down asks "Did the Engineer reject this claim?".
- After a rejection, What's next asks "What now?": "Accept it", keep talking (write a follow-up, or "Remind me"), or
  "Mark as in dispute". If the contract sets a last day to challenge a rejection, it's shown there.
- "In dispute" is a state, not a set of steps. The event keeps the claim and all its records together, says since when, and
  stays quiet until someone presses "It's ended" and says how: settled, won, lost or dropped. Anything won is suggested for the next
  IPA. Threadline doesn't track dispute deadlines or write dispute documents, so those need a lawyer.
  Other work on the same event carries on.
- An event that reads like a monthly payment asks managers "Is this a payment, not an event?". Moving it takes its
  records to that month and puts the empty event in the Bin.
- "What's happened" holds only things that happened, newest first, tied together by the orange thread: emails, notes,
  documents sent and milestones, with who from or to. Due dates are in What's next and the Calendar. A record filed
  elsewhere too shows "Also in", with links. Private records show only to their owner, and drafts never appear.
- "Add" adds a note or file, something you sent, a milestone, or a due date of your own.
- "Mark as sent": Threadline never sends, so you mark a published document sent with the date, recipient and how, and
  optionally the date they received it; or label a sent email as a notice, claim or RFI. It completes the matching
  due date. A published document shows "Published, not marked as sent" until then.
- Milestones come from a fixed list (Became aware, Effects ended, RFI answered, Claim agreed, Claim rejected, No claim
  needed, Settled, Reopened). On a payment they are Work suspended, Work resumed and Contract terminated. Correcting a
  milestone's date moves the due dates counted from it.
- "Drafts and published documents" lists your own drafts, which only you see, and what's been published.

Claims, RFIs and responses
- One drafting page serves notices, claims, RFIs, and responses and follow-ups to emails. Notice, Claim and RFI are on
  each event under "Or write your own", and What's next has "Write the claim" and the like when one is due. A payment
  has Follow-up and Notice. A notice is short and precise, names the clause, and states no amounts. "Draft response" is on your
  own emails in the Inbox, received or sent, filed or not. Emails that look like phishing have no Draft response.
- While the AI writes, the orange thread spells out the work: cultivating facts, running through timelines, checking
  the contract. You can leave the page and come back.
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
  write claims, RFIs or letters. Asked for one, it links to the event to use Claim or RFI under "Or write your own" (listing the
  likely events when it isn't clear which), or to the email to use Draft response. Nothing is ever sent.
- Chats are private to the person who wrote them.

Contract
- Three tabs: "Full contract", "Contract dates" and "Project details".
- A project manager uploads the contract here as a PDF or a Word file: "Upload the contract", or "Upload a new version" to replace it.
  Threadline shows what it read first: the parts, the first clauses, and anything that looks wrong, such as blank pages or
  skipped clause numbers. Nothing uses it until the manager presses "Use this contract". Scans can't be read yet.
- A new version suggests changes to contract dates people already accepted, and a manager accepts each one.
- "Changes to the contract" is below the text. It shows the price and completion date as they stand, once a manager has checked what was
  signed, then each change with "Why?", which quotes the document and links to its event. The contract's own text is never edited.
- "Work, price and time" lists variation orders and agreed claims. Something only agreed in an email isn't listed until an order
  arrives. "Terms" lists signed amendments: a manager chooses "Add a signed amendment" and confirms both sides signed it. New
  times in it are suggested, and change due dates only once a manager accepts them in Contract dates.
- The contract's full text, part by part, with a contents list. Links from due dates and chatbot answers open
  the exact clause and highlight the quoted words for a few seconds.
- Contract priority, below the text: the order of the contract's parts when they conflict. The chatbot follows it.
- Contract dates (a tab): one row per time limit, already filled in with what the AI read in the contract, why, and a
  link to the clause. "Accept" takes one, and "Accept all" takes the rest; anyone can accept the first time. Only a
  project manager can change one, and others can "Ask a manager", which goes to the managers' Today page. "Read the
  contract again" reads it afresh; dates already accepted stay as they are unless a manager agrees to a change. "No fixed period" and "Not found" are kept
  apart, and a gap is never filled with a standard-form period. Before a manager changes a confirmed date, it lists
  the open due dates that will move; done dates and dates changed by hand stay.
- Where the contract gives no number of days, a manager can add their own target. It's shown as theirs, never the
  contract's, and is never late. If the contract does give a number Threadline missed, choose "A fixed period".
- Project details (a tab): the project's name, its employer, contractor and engineer, the references its emails quote, and
  the currency for payments. Below them are project members (managers add people by username, from any company),
  contract statements the whole project shares with the chatbot, your AI reports, AI checks, and "Delete project".

Reporting AI mistakes
- People can report an AI due date that doesn't apply, a dismissed suggestion, a wrong source, or a chat answer.
  Use "This source is wrong" in a Why? popup, or "Not helpful" under a chat answer. Each has optional comments.
- Reports are kept for the person and listed in Contract, Project details. They're shared with the Threadline team only when the
  person ticks "Escalate".

Settings
- At the bottom of the menu, beside Sign out. It's for you and your company, and is the same in every project. A project's
  own details are in the Contract page's tabs instead.
- Your email forwarding: you connect one mailbox for all your projects, to get a secret URL for an inbound email
  service such as Postmark. Each email goes to the project of its thread, or the one project whose reference it
  quotes, or the project the AI is sure of; otherwise it waits in "Choose a project" in your Inbox. Emails belong
  to the person whose mailbox they arrive in.
- Chatbot preferences: how you like answers written. Private to you, and used in all your projects.
- Company email domains: your company's own domains, suggested from your team's addresses (public providers such
  as gmail.com are never suggested or accepted). Threadline uses them to tell which emails stayed inside the
  company. Company administrators change them.
- Deleted projects: shown when there's one you can restore.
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
- Sending emails, connecting directly to Outlook, reading scanned contracts,
  and resetting passwords."""
