// Shapes returned by the Django API.
export interface Project {
  id: string;
  name: string;
  employer_name: string;
  contractor_name: string;
  engineer_name: string;
  // Codes only this project's emails carry, such as a contract number. New emails quoting one land here.
  mail_references?: string[];
  // Payments are shown in this currency, such as "AED".
  currency?: string;
  my_role: "manager" | "member" | null;
  can_manage: boolean;
}

/** A project someone deleted, which its managers can restore. */
export interface DeletedProject {
  id: string;
  name: string;
  deleted_at: string;
  deleted_by: string;
}

export interface Member {
  id: string;
  user_id: string;
  username: string;
  display_name: string;
  email: string;
  role: "manager" | "member";
}

/** What caused an event. */
export type EventType = "variation" | "access_delay" | "information_delay" | "site_conditions" | "other";

export interface EventSummary {
  id: string;
  title: string;
  description: string;
  // Empty only on an older event nobody has given one. type_name is what the person calls it, when it's Other.
  type?: EventType | "";
  type_name?: string;
  occurred_on: string | null;
  status: "open" | "closed";
  // "In dispute" for any event, or where a variation is at, such as "Not agreed". Otherwise empty.
  where?: string;
  item_count: number;
  last_activity: string | null;
  next_due: string | null;
  next_due_id?: string | null;
  // Suggested due dates waiting for someone to confirm or dismiss them.
  // Suggestion cards waiting for a decision.
  suggestion_count?: number;
}

export interface SourceClause {
  chunk_id: string | null;
  label: string;
  quote: string;
}

export interface SourceRecord {
  item_id: string;
  event_id: string;
  title: string;
  date: string;
}

/** Where a due date comes from: the clause, the record that started the clock, and who added it. */
export interface DueDateSource {
  why?: DueWhy;
  id: string;
  action: string;
  due_date: string | null;
  start_date: string;
  period_days: number | null;
  day_basis: "calendar" | "working";
  origin: "ai" | "manual" | "suggested";
  reason: string;
  confirmed_by?: string;
  clause: SourceClause | null;
  start_record: SourceRecord | null;
  calculated_due_date?: string | null;
  override?: { date: string; reason: string } | null;
}

export interface SentAs {
  sent_id: string;
  document_kind: string;
  document_label: string;
  received_on: string | null;
  method: string;
  recipient: string;
  publication_id?: string | null;
}

/** Everything behind a due date: the clause, the record that started the clock, and the count. */
export interface DueWhy {
  clause: { chunk_id: string | null; label: string; quote: string } | null;
  record: { item_id: string; title: string; date: string; link: string } | null;
  // Something else worth knowing about it, such as why late money isn't added to another IPA.
  note?: string;
  // What started the clock, in words, for when there's no record to open.
  started: string;
  start: string | null;
  start_label: string;
  days: number | null;
  basis: string;
  due: string | null;
  origin: "ai" | "manual" | "contract" | "target";
  // Who typed the period, when it isn't the contract's own words, or set it as their own target.
  entered_by: string | null;
  target_by: string | null;
  // Changed by hand: due above is still the counted date.
  changed: { to: string; reason: string } | null;
  // For a date the AI suggested: who accepted it, and the AI's reason.
  accepted_by: string | null;
  reason: string;
  // The event or payment the date is on, so there's always somewhere to check it.
  place: { title: string; link: string };
}

/** One thing in What's next. A card is a suggestion from an email; the rest are steps worked out by code. */
/** A person's own date where the contract gives none. Never a deadline. */
export interface Target { on: string; days: number; basis: string; by: string }
/** Something sent that's waiting for a reply, and the day someone asked to be reminded. */
export interface Chase { sent_id: string; title: string; sent_on: string; remind_on: string | null; target: Target | null }
export interface NextStep {
  id: string;
  kind: "card" | "write" | "want_claim" | "outcome" | "answer" | "aware" | "due" | "contract_date" | "close" | "ai_failed" | "held" | "is_payment" | "is_variation" | "rejected" | "in_dispute"
    | "accepted" | "order" | "first" | "instruction" | "price" | "reply" | "protect" | "difference" | "not_variation" | "cancelled" | "in_payments";
  title: string;
  subject?: string;
  text: string;
  due_date: string | null;
  deadline_id: string | null;
  // Changed by hand: why.due is the counted date.
  date_changed: boolean;
  why: DueWhy | null;
  // Someone else's turn, so it comes last.
  waiting: boolean;
  // Who has to act, when it isn't you. The Engineer certifies and answers; the Employer pays.
  holder?: "engineer" | "employer" | null;
  issue_id?: string;
  card?: SuggestionCard;
  document?: string;
  // Your own document so far. Drafts are private, so colleagues see their own.
  progress?: { state: "new" | "draft" | "published"; draft_id?: string; publication_id?: string };
  decline?: { label: string; action: string; body: unknown };
  can_end_effects?: boolean;
  aware_on?: string;
  follow_up_item_id?: string | null;
  chase?: Chase | null;
  reminded?: boolean;
  target?: Target | null;
  rule?: string;
  // "Is this a payment, not an event?": the months it could move to, and the likeliest.
  choices?: { id: string; month: string }[];
  payment_id?: string | null;
  // Money the Engineer agreed on a variation, which can be paid whatever happens to the rest.
  paid_anyway?: string | null;
  // An email to read before the AI does.
  item_id?: string;
  link?: string;
  // The Engineer said the price or time is still being discussed.
  talking?: boolean;
}

/** The same, on a payment. short names the month too, for a list of several. */
export interface PaymentStep extends Omit<NextStep, "kind"> {
  kind: "card" | "write" | "contract_date" | "due" | "statement" | "ipc" | "invoice" | "money" | "paid" | "refused" | "unexplained" | "agreed" | "variation" | "interest" | "fixed";
  // Money agreed on a claim, to ask for in this month's IPA: where it came from.
  event_id?: string;
  short: string;
  payment: { id: string; title: string; month: string };
  // A variation the Engineer agreed, whose money this month's IPA can ask for.
  variation?: { id: string; event_id: string; title: string; part_before?: boolean };
  line_id?: string;
  // On the IPA: what belongs in it and what doesn't, each with the payments it came from.
  remember?: { text: string; payments: { id: string; title: string; month: string }[] }[];
  // Interest on late months: which months, and the contract's own words for it.
  late_ids?: string[];
  clause?: { chunk_id: string; label: string; quote: string } | null;
  // Late, so what it cost you can be claimed.
  can_claim?: boolean;
  // Asking the Engineer why work was left out: your own email to answer, or a message to copy.
  ask_why?: { item_id: string | null; text: string };
  // A notice of suspension or termination whose notice period is over.
  ended?: boolean;
  not_fixed?: boolean;
}

export interface SettledRow {
  issue_id: string;
  label: string;
  on: string | null;
  kind: string;
  // A claim that was agreed: what was won, and the payment whose statement asked for the money.
  agreed?: { days: number | null; amount: number | null; words: string; asked_for_in: { id: string; month: string } | null };
}
export interface EventNext {
  items: NextStep[];
  settled: SettledRow[];
}

export interface TimelineEntry {
  id: string;
  // milestone: one line from a fixed list. sent: a document marked as sent. published: published, not marked as sent.
  kind: "manual" | "action" | "email" | "document" | "milestone" | "sent" | "published" | "receipt";
  date: string;
  title: string;
  body: string;
  responds_to_id: string | null;
  status: "open" | "done" | "not_applicable" | null;
  // Emails only: whether it came in or went out.
  direction?: "received" | "sent" | null;
  // Other events this record is also filed under.
  also_in?: EventRef[];
  // Records only: who it belongs to, whether it's yours to change, and whether only you can see it.
  owner?: string;
  mine?: boolean;
  private?: boolean;
  // Who it came from (received) or went to (sent).
  party?: string;
  // Set when this row is a document marked as sent, or an email marked as one.
  sent_as?: SentAs;
  milestone_kind?: string;
  document_kind?: string;
  publication_id?: string | null;
  files?: { id: string; filename: string }[];
}

export type ReportKind = "due_date_not_applicable" | "due_date_dismissed" | "wrong_source" | "chat_answer";
export type ReportStatus = "open" | "reviewing" | "fixed" | "wont_fix";

export interface MyReport {
  id: string;
  kind: ReportKind;
  kind_label: string;
  comment: string;
  escalated: boolean;
  status: ReportStatus;
  status_label: string;
  created_at: string;
}

export interface StaffReport {
  id: string;
  kind: ReportKind;
  kind_label: string;
  comment: string;
  status: ReportStatus;
  status_label: string;
  company: string;
  project_name: string;
  reporter: string;
  created_at: string;
}

export interface StaffReportDetail extends StaffReport {
  snapshot: Record<string, unknown>;
  staff_note: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface EventDetail extends Omit<EventSummary, "item_count" | "last_activity" | "next_due"> {
  timeline: TimelineEntry[];
  suggested_due_dates?: DueDateSource[];
  // When you became aware of it, which a notice counts from. Empty means the first record's date.
  aware_on?: string | null;
  // Turned down by a person, and can be asked again.
  notice_not_needed?: boolean;
  first_step_not_needed?: boolean;
  // Set while the event is in the Bin: it can be read, but nothing can be added until it's restored.
  binned_at?: string | null;
  // Every reference in the event's records.
  references?: string[];
  // Set when the ID is a payment's file: the app opens that instead.
  payment_id?: string;
  // Set when it's a variation.
  variation?: VariationDetails | null;
  // What this event claims for, when it was opened from somewhere else.
  came_from?: { kind: "payment"; title: string; link: string } | null;
}

export interface BinnedEvent {
  id: string;
  title: string;
  binned_at: string;
  binned_by: string;
  item_count: number;
}

export interface BinnedItem {
  id: string;
  title: string;
  binned_at: string;
  binned_by: string;
  kind: string;
  occurred_on: string;
}

export interface BinContents {
  can_restore: boolean;
  events: BinnedEvent[];
  items: BinnedItem[];
}

// choose_project: waiting for its owner to say which project it belongs to.
export type InboxTab = "action" | "filed" | "not_relevant" | "you" | "choose_project";

export interface Suggestion {
  id: string;
  type: "existing_event" | "new_event" | "not_relevant";
  reason: string;
  event_id: string | null;
  event_title: string | null;
  title: string;
  description: string;
  occurred_on: string | null;
  // Every event an existing-event suggestion names, main one first. Meeting minutes can name several.
  events?: EventRef[];
  // What caused a suggested new event, and the email's own words that show it. Empty when a person has to pick.
  cause?: EventType | null;
  cause_label?: string;
  cause_name?: string;
  cause_quote?: string;
  // False when the email only reports a change that was said out loud.
  in_writing?: boolean;
  // How a suggested variation began. See VariationDetails.
  began?: Began;
}

export interface EventRef {
  id: string;
  title: string;
  // Set when it's a payment rather than an event.
  payment_id?: string | undefined;
}

export interface EmailInfo {
  direction: "received" | "sent";
  from: string;
  to: string[];
  cc: string[];
  attachments: string[];
}

export interface Item {
  id: string;
  type: string;
  title: string;
  body: string;
  occurred_on: string;
  added_at: string;
  event_id: string | null;
  event_title: string | null;
  tab: InboxTab;
  // Where the item lives. The inbox also lists emails waiting for a project and Not relevant emails from every project.
  project_id?: string;
  project_name?: string;
  email: EmailInfo | null;
  suggestion: Suggestion | null;
  not_relevant?: boolean;
  // Every event the item is filed under. event_id and event_title are the first of these.
  events?: EventRef[];
  // Attachments as kept, with the text read from each.
  files?: AttachmentFile[];
  // Why the email looks like phishing, when it does.
  suspicious_reason?: string;
  // Words that seem written to the AI, until someone has looked at the email.
  held?: string;
  // Document references found in it, such as "EI-047" or "IPC 7".
  references?: string[];
  // Filed with "Keep private": only its owner sees it. Unfiled items are private anyway.
  private?: boolean;
  owner?: string;
  mine?: boolean;
  // A visible item this unfiled email copies, and what it was marked a copy of.
  duplicate?: DuplicateMatch | null;
  duplicate_of?: { item_id: string; title: string } | null;
}

export interface DuplicateMatch {
  item_id: string;
  title: string;
  how: "exact" | "forwarded";
  owner: string;
  events: EventRef[];
}

export interface AttachmentFile {
  id: string;
  filename: string;
  size: number;
  text_source: "text" | "ocr" | "mixed" | "none" | "unsupported" | "too_large";
  text: string;
  truncated: boolean;
}

export interface Brief {
  new_today: number;
  decisions_needed: number;
  due_soon: number;
}

export interface CalendarDay {
  // A payment's due date has its ID; everything else belongs to an event. why is set when the date isn't a saved due date.
  entries: { id: string; kind: "due" | "event" | "action"; label: string; event_id: string | null; payment_id?: string; why?: DueWhy | null }[];
  items: { id: string; title: string; event_id: string | null }[];
}

export type CalendarMonth = Record<string, CalendarDay>;

export interface ContractPart {
  id: string;
  name: string;
  document: string;
  precedence_rank: number | null;
}

export interface ContractSummary {
  parts: ContractPart[];
  documents: { title: string; version: number; status: string; error: string }[];
  can_manage: boolean;
  // An upload a manager still has to check. Nothing uses it yet. Never set for anyone else.
  to_check?: ContractCheck | null;
}

/** What was read from an uploaded contract, to check before it's used. */
export interface ContractCheck {
  id: string;
  file: string;
  uploaded_by: string;
  replaces: boolean;
  // An amendment is added beside the contract, once it's confirmed as signed by both sides.
  amendment?: boolean;
  // Word files have no pages until they're printed.
  pages: number | null;
  clauses: number;
  words: number;
  warnings: string[];
  parts: { name: string; sections: number; first: string[] }[];
}

/** Where a change comes from: the event, and the shared email whose words say so. */
export interface ContractChange {
  id: string;
  kind: "variation" | "claim";
  label: string;
  number: string;
  title: string;
  on: string | null;
  amount: number | null;
  days: number | null;
  note: string;
  event: { id: string; title: string; link: string };
  // Null when someone recorded it by hand.
  record: { title: string; date: string; quote: string; link: string } | null;
}

export interface ContractAmendment {
  id: string;
  title: string;
  on: string | null;
  dates: { rule: string; label: string; from: string; to: string; status: "suggested" | "confirmed"; quote: string }[];
  event: { id: string; title: string; link: string } | null;
  chunk_id: string | null;
}

/** What has changed since the contract was signed. Worked out from what's recorded, never typed. */
export interface ContractChanges {
  price: { original: number | null; change: number; now: number | null };
  completion: { original: string | null; days: number; now: string | null };
  // Whether a manager has checked the price and date in the signed contract.
  confirmed: boolean;
  confirmed_by: string | null;
  // What the contract's own words give, until then.
  suggested: { price?: { value: number; clause: ContractDateClause }; completion_on?: { value: string; clause: ContractDateClause } };
  work: ContractChange[];
  terms: ContractAmendment[];
  can_manage: boolean;
}

export interface ContractChunkText {
  id: string;
  heading: string;
  clause_refs: string[];
  text: string;
}

export interface ContractPartText {
  id: string | null;
  name: string;
  precedence_rank: number | null;
  chunks: ContractChunkText[];
}

export interface Citation {
  key: string;
  chunk_id?: string | null;
  kind: "clause" | "event" | "item" | "note" | "other";
  label: string;
  excerpt: string;
  event_id: string | null;
  item_id: string | null;
  // A record only you can see. The answer shows a lock beside it.
  private?: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  citations: Citation[];
  rating?: number | null;
  // The answer could read records only you can see, whether or not it cited them.
  private_in_reach?: boolean;
  // Figures in the answer that aren't in anything it was given.
  unsourced?: string[];
}

export interface ChatThreadSummary {
  id: string;
  title: string;
  updated_at: string;
}

export interface ChatThreadDetail {
  id: string;
  title: string;
  messages: ChatMessage[];
}

export interface AskResponse {
  thread_id: string;
  message: ChatMessage;
}

// Forwarding for the signed-in person's own mailbox. Nobody sees a colleague's.
export interface Forwarding {
  active: boolean;
  address: string;
  url?: string;
}

export interface Note {
  id: string;
  note_type: "preference" | "contract_statement";
  text: string;
}

/** One of the AI's facts: a statement with the exact words it rests on. See backend/drafting/serializers.py. */
export interface DraftFact {
  key: string;
  statement: string;
  quote: string;
  source: "record" | "clause" | "comment";
  rejected: boolean;
  internal: boolean;
  record?: { id: string; title: string; event_id: string | null };
  clause?: { chunk_id: string; label: string };
}

export interface DraftSentence {
  id: string;
  text: string;
  facts: string[];
  unsourced: boolean;
  from_comments: boolean;
  rejected: boolean;
}

export interface DraftComment {
  id: string;
  text: string;
  upload_name: string;
  used: boolean;
}

export interface StrongerSuggestion {
  text: string;
  why: string;
  clause: { chunk_id: string; label: string } | null;
}

export interface Draft {
  id: string;
  kind: "notice" | "claim" | "rfi" | "response" | "suspension" | "termination" | "price" | "confirmation";
  title: string;
  status: "writing" | "ready" | "failed";
  error: string;
  event?: EventRef;
  item?: { id: string; title: string; private: boolean; events: { id: string; title: string }[] };
  follow_up: boolean;
  follow_up_suggested: boolean;
  versions: number[];
  latest: number | null;
  version: { number: number; note: string; created_at: string; rejected_facts?: string[]; sections: { heading: string; sentences: DraftSentence[] }[] } | null;
  facts: Record<string, DraftFact>;
  comments: DraftComment[];
  can_redraft: boolean;
  stronger: { version?: number; items?: StrongerSuggestion[] };
  publications: { id: string; number: number; version: number; published_at: string }[];
}

export interface CompanyDomains {
  domains: string[];
  suggested: string[];
  can_edit: boolean;
}

export interface DraftSummary {
  id: string;
  kind: Draft["kind"];
  title: string;
  status: Draft["status"];
  created_at: string;
  follow_up: boolean;
  item_id: string | null;
}

export interface PublishWarnings {
  private_wording: { wording: string; sentence: string; item_id: string; item_title: string }[];
  unshared: { item_id: string; item_title: string; can_share: boolean }[];
  audience: { label: string; people: string[] };
  // Figures the draft states that no source gives, and wording that could cost you.
  figures?: { figure: string; sentence: string }[];
  wording?: { why: string; words: string; sentence: string }[];
}

export interface PublishedFact {
  statement: string;
  quote: string;
  source: DraftFact["source"];
  internal: boolean;
  record?: { id: string; title: string };
  clause?: { chunk_id: string; label: string };
}

/** A published claim, RFI or shared response: fixed text the whole project reads. */
export interface Publication {
  id: string;
  number: number;
  kind: Draft["kind"];
  title: string;
  published_at: string;
  published_by: string;
  mine: boolean;
  draft_id: string | null;
  event: EventRef | null;
  item_id: string | null;
  sent_version: { id: string; title: string } | null;
  latest: boolean;
  sections?: { heading: string; sentences: { id: string; text: string; facts: string[] }[] }[];
  facts?: Record<string, PublishedFact>;
}

export interface HistoryEntry {
  action: string;
  at: string;
  by: string;
  changes: Record<string, unknown>;
  private_details: { private_wording: PublishWarnings["private_wording"]; unshared: PublishWarnings["unshared"] } | null;
}

/** The approval popup: internal facts a version uses, and files on internal records that could be appendices. */
export interface InternalApproval {
  version: number;
  needed: boolean;
  approved: boolean;
  facts: { key: string; statement: string; quote: string; record: string }[];
  files: { id: string; filename: string; record: string }[];
  appendix_files: string[];
  rejected?: string[];
}

export type ContractDateState = "period" | "no_fixed_period" | "not_found";

export interface ContractDateClause {
  chunk_id: string | null;
  label: string;
  quote: string;
}

/** A clause to look at before accepting. days is null when it gives more than one number. */
export interface ClauseToCheck extends ContractDateClause { days: number | null; basis: string }

export interface ContractDateValues {
  state: ContractDateState | null;
  period_days: number | null;
  day_basis: "calendar" | "working";
  counted_from: string;
  counted_from_label: string;
}

export interface ContractDate extends ContractDateValues {
  rule: string;
  label: string;
  // confirmed: in use. to_check: the AI read it, nobody agreed yet. change_suggested: a new reading differs. empty: nothing yet.
  status: "confirmed" | "to_check" | "change_suggested" | "empty";
  clause: ContractDateClause | null;
  confirmed_by: string | null;
  confirmed_at: string | null;
  entered_by_hand: boolean;
  target?: { days: number; basis: string; by: string } | null;
  can_target?: boolean;
  asked_by: string | null;
  asked_at: string | null;
  suggested: (ContractDateValues & { reason: string; clause: ContractDateClause | null; question: string | null; check?: { why: string; clauses: ClauseToCheck[] } | null }) | null;
}

/** How often the AI's answers failed a check, or it didn't answer. */
export interface AiProblems { problems: { area: string; problem: string; count: number }[]; days: number }

export interface ContractReading {
  // null: the contract hasn't been read. failed: the AI service didn't answer, or the reading was lost.
  state: "reading" | "done" | "failed" | "not_set_up" | null;
  read_at: string | null;
  found: number;
  has_contract: boolean;
}

export interface ContractDates {
  dates: ContractDate[];
  can_edit: boolean;
  reading?: ContractReading;
}

export interface DueDateMove {
  deadline_id: string;
  event_id: string;
  event_title: string;
  action: string;
  from: string | null;
  to: string | null;
}

export interface SuggestionEdit {
  key: string;
  label: string;
  kind: "date" | "choice";
  value: string | null;
  ai_value: string | null;
  options?: { id: string; label: string }[];
}

export interface SuggestionCard {
  id: string;
  type: string;
  title: string;
  action: string;
  // "Is this your notice?": which document it asks about.
  document?: string | null;
  small: boolean;
  reason: string;
  new_evidence: string;
  event: EventRef | null;
  issue_id: string | null;
  payment?: { id: string; month: string; asked: number | null } | null;
  // A payment or variation card's form, filled in from the email. quote is where the amount was found. days and answer
  // are only on a variation's, with what was asked for.
  form?: { on: string | null; amount: string | null; quote: string; lines: { kind: string; amount: string; quote: string }[]; days?: number | null; answer?: string; number?: string; asked?: { amount: number | null; days: number | null; on?: string | null } } | null;
  // link opens the record where this person can see it: on its event or payment, or in their own inbox.
  sources: { item_id: string; title: string; date: string; quote: string; link: string }[];
  clause: { chunk_id: string; label: string; quote: string } | null;
  // Why a notice may be worth sending: who caused it, and the clause that may give more time or money for that.
  cause?: string | null;
  entitlement?: { chunk_id: string; label: string; quote: string } | null;
  // "Threadline says … → Email says …", one tick each.
  changes: { field: string; label: string; current: string; proposed: string }[];
  edits: SuggestionEdit[];
  edited: boolean;
  // What looks wrong about the email behind it, such as who it's from.
  checks?: string[];
  due_date: string | null;
  can_remind: boolean;
  remind_at: string | null;
  dismiss_reasons: { id: string; label: string }[];
}

/** What was asked for, or agreed, on a variation. Null when it isn't recorded. Zero days means no extra time. */
export interface ChangeFigures { amount: number | null; days: number | null; on: string | null }

/** You were told to make a change, you think it's one and nobody has said so, or they asked for a proposal. */
export type Began = "instructed" | "noticed" | "requested";

/** What a variation adds to its event: what was asked for, what the Engineer agreed and where that's got to. */
export interface VariationDetails {
  // What the letters call it, such as "EI-044".
  reference: string;
  instructed_on: string | null;
  // False when it was only said out loud.
  in_writing: boolean;
  began?: Began;
  // They want a proposal before ordering it, and the order once it came. Only an order lets the work start.
  proposal_asked_on?: string | null;
  order?: { number: string; on: string } | null;
  stage: "accepted" | "verbal" | "price" | "answer" | "decide" | "statement" | "finish" | "closed";
  status: string;
  asked: ChangeFigures;
  answer: "agreed" | "less" | "not_variation" | "cancelled" | null;
  // The day the Engineer last said it's still being discussed.
  discussed_on?: string | null;
  agreed: ChangeFigures;
  rest_accepted: boolean;
  // What isn't agreed is being claimed on this event.
  claimed: boolean;
  // The payment whose statement asked for the agreed money.
  payment: { id: string; month: string } | null;
  // Earlier IPAs that asked for only part of it.
  part_payments?: { id: string; month: string }[];
}

/** The top thing on one event or payment, and how many more are waiting there. */
export interface TodayItem {
  id: string;
  title: string;
  text: string;
  due_date: string | null;
  overdue: boolean;
  more: number;
  // What it's about, for its question mark.
  kind?: string;
  document?: string | null;
  subject?: string;
  can_end_effects?: boolean;
  card_type?: string | null;
  event?: EventRef;
  payment?: { id: string; title: string; month: string };
  holder?: "engineer" | "employer" | null;
}

export type SmallUpdate =
  | ({ kind: "suggestion" } & SuggestionCard)
  | { kind: "filing"; id: string; reason?: string; item: { id: string; title: string; date?: string }; event: EventRef };

export interface Today {
  items: TodayItem[];
  shown: number;
  small: SmallUpdate[];
  // Contract dates colleagues asked a manager to check.
  asked: { rule: string; label: string; asked_by: string }[];
}

/** One step held against its deadline. days is late when positive and early when negative, or how long it took or has waited. */
export interface HealthStep {
  state: "not_started" | "waiting" | "still_late" | "early" | "on_time" | "late" | "took";
  days: number | null;
  due: string | null;
  on: string | null;
}
/** Against the deadline, or "none" when the contract gives none and it's how long they take. */
export interface HealthAverage { against: "deadline" | "none"; days: number; count: number; still_waiting: number }

export interface PaymentRow {
  id: string;
  month: string;
  month_label: string;
  // What people call it: the 7 in "IPC 7". Null when no record says.
  number?: number | null;
  asked: number | null;
  certified: number | null;
  paid: number;
  // The tax invoice with its VAT, or the certified amount until there is one.
  owed?: number | null;
  status: string;
  stage: "statement_due" | "waiting_ipc" | "tax_invoice" | "waiting_payment" | "paid";
  overdue: number;
  refused: number;
  due: { statement: string | null; ipc: string | null; payment: string | null };
  no_tax_invoice: boolean;
  event_id: string | null;
  // Where its emails are filed. Used like an event ID when filing.
  file_id?: string;
  follow_up_item_id: string | null;
  // On the list only.
  health?: { certification: HealthStep; payment: HealthStep };
}

export interface PaymentDetail extends PaymentRow {
  // When each step happened, or null while it hasn't.
  dates: { statement: string | null; statement_received: string | null; certified: string | null; invoice: string | null; paid: string | null };
  // amount includes VAT, so it's what the Employer owes. suggested is where the form starts.
  invoice?: { number: string; amount: number | null; suggested: number | null };
  invoice_not_needed: boolean;
  // The event disputing refused work, when there is one.
  event_title: string | null;
  deductions: { id: string; kind: string; label: string; amount: number }[];
  refused_lines: { id: string; amount: number; decision: string; decision_label: string }[];
  receipts?: { id: string; amount: number; on: string }[];
  // Its emails, notes, sent documents and money received, in the same shape as an event's trail.
  timeline: TimelineEntry[];
  next: PaymentStep[];
  why?: { counted_from: string } | null;
  closed_on: string | null;
}

export interface Payments {
  payments: PaymentRow[];
  currency: string;
  overdue_total: number;
  refused_total: number;
  health?: { certification: HealthAverage | null; payment: HealthAverage | null };
  // The most urgent thing on each payment that needs someone.
  next: (PaymentStep & { more: number })[];
}
