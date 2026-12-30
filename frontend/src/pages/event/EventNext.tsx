import { useState } from "react";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEventNext, useProjectMutation } from "../../api/queries";
import type { Draft, EventDetail, NextStep, SettledRow } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { dayLabel, daysUntil, dueWords, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { ContractDateCheck } from "../contractDates/ContractDateCheck";
import { KIND_NOUN } from "../drafting/DraftPage";
import { DisputeStep } from "../disputes/DisputeStep";
import { LookedAt } from "../inbox/HeldEmail";
import { ChaseButton, ChasePanels, OwnDates, remindOption, type ChasePanel } from "../next/Chase";
import { ChangeDate, DateForm, NextBox, NextItem, option, WhyDue } from "../next/NextBox";
import { sendReport } from "../reports/ReportForm";
import { SuggestionCard } from "../today/SuggestionCard";
import { Decided, isVariationStep, VariationNextStep } from "../variations/VariationNext";
import { AgreedForm } from "./AgreedForm";
import { EarlyStep, isEarlyStep, TurnedDown } from "./EarlyStep";
import { MarkSentForm } from "./TrailActions";

export const NOTHING_NEXT = "Nothing needed right now. If a new email changes that, you'll see it here.";

/** "Fully detailed claim due in 20 days", or the plain title when there's no date. */
export function nextTitle(step: { title: string; subject?: string | undefined; due_date: string | null }) {
  if (!step.due_date || !step.subject) return step.title;
  const words = dueWords(step.due_date);
  // Two numbers side by side read as one: "AED 3,400,000, 54 days late".
  return `${step.subject}${/\d$/.test(step.subject) && /^\d/.test(words) ? "," : ""} ${words}`;
}

/** Start a notice, claim or RFI and open it straight away. */
export function useStartDraft(home: string) {
  const project = useProject();
  const navigate = useNavigate();
  const start = useProjectMutation(project.id, (kind: string) => sendJson<Draft>(projectPath(project.id, `${home}/drafts/`), "POST", { kind }));
  return { start, write: (kind: string) => start.mutate(kind, { onSuccess: (draft) => navigate(`/drafts/${draft.id}`) }) };
}

/** The AI didn't answer when these emails came in. Threadline tries again by itself; this is for not waiting. */
function ReadAgain({ step, home }: { step: NextStep; home: string }) {
  const project = useProject();
  const act = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `${home}/read-again/`), "POST"));
  return (
    <NextItem title={step.title} text={step.text} actions={act.isSuccess ? <p role="status">Reading them again. Anything found appears here.</p>
      : <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate(undefined)}>Try again</button>}>
      {act.isError && <Failed error={act.error} />}
    </NextItem>
  );
}

/** An event that reads like a monthly payment: move it to its month, or say it really is an event. */
function IsPayment({ step, home }: { step: NextStep; home: string }) {
  const project = useProject();
  const navigate = useNavigate();
  const choices = step.choices ?? [];
  const [month, setMonth] = useState(step.payment_id ?? choices[0]?.id ?? "");
  const act = useProjectMutation(project.id, (body: unknown) => sendJson<{ payment_id: string | null }>(projectPath(project.id, `${home}/move-to-payment/`), "POST", body));
  const move = () => act.mutateAsync({ payment_id: month }).then(({ payment_id }) => navigate(`/payments?payment=${payment_id}`), () => undefined);
  return (
    <NextItem title={step.title} text={step.text}>
      {choices.length === 0 && <p>Add its month in <Link to="/payments">Payments</Link> first, then come back to move it.</p>}
      <div className="next-form">
        {choices.length > 0 && (
          <>
            <label className="field">Which month?<select value={month} onChange={(event) => setMonth(event.target.value)}>{choices.map((choice) => <option key={choice.id} value={choice.id}>{choice.month}</option>)}</select></label>
            <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => void move()}>Move it to Payments</button>
          </>
        )}
        <button type="button" className="btn btn-quiet" disabled={act.isPending} onClick={() => act.mutate({ stays_event: true })}>No, it's an event</button>
      </div>
      {act.isError && <Failed error={act.error} />}
    </NextItem>
  );
}

/** An event that reads like a change to the work: say it's a variation, or that it isn't. Nothing on it moves either way. */
function IsVariation({ step, home }: { step: NextStep; home: string }) {
  const project = useProject();
  const act = useProjectMutation(project.id, ({ path, method, body }: { path: string; method: "POST" | "PATCH"; body: unknown }) => sendJson(projectPath(project.id, path), method, body));
  return (
    <NextItem title={step.title} text={step.text} help={<Term name="variation" />} actions={
      <>
        <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => act.mutate({ path: `${home}/`, method: "PATCH", body: { type: "variation" } })}>Yes, it's a variation</button>
        <button type="button" className="btn btn-quiet" disabled={act.isPending} onClick={() => act.mutate({ path: `${home}/move-to-payment/`, method: "POST", body: { stays_event: true } })}>No</button>
      </>
    }>
      {act.isError && <Failed error={act.error} />}
    </NextItem>
  );
}

type Panel = "" | ChasePanel | "why" | "date" | "main" | "end" | "aware";

/** One step. home is where it belongs, such as "events/<id>". */
export function Step({ step, home, onClose }: { step: NextStep; home: string; onClose?: () => void }) {
  const project = useProject();
  const toast = useToast();
  const [panel, setPanel] = useState<Panel>("");
  const [reply, setReply] = useState<"" | "agreed" | "rejected">("");
  const { start, write } = useStartDraft(home);
  const toggle = (next: Panel) => setPanel(panel === next ? "" : next);
  const act = useProjectMutation(project.id, ({ path, method = "POST", body }: { path: string; method?: "POST" | "PATCH"; body?: unknown }) =>
    sendJson(projectPath(project.id, path), method, body ?? {}),
  );
  // Reopening asks "Do you want to claim?" again, so undoing "Not needed" on a claim also answers it as before.
  const undo = async (action: string) => {
    await act.mutateAsync({ path: `issues/${step.issue_id}/reopen/` }).catch(() => undefined);
    if (action === "claim" && step.document === "claim") act.mutate({ path: `issues/${step.issue_id}/claim/`, body: { wants_claim: true } });
  };
  // Awaited rather than passed as onSuccess: a finished step leaves the page, and its onSuccess would go with it.
  const issue = (action: string, body?: unknown, done?: string) =>
    act.mutateAsync({ path: `issues/${step.issue_id}/${action}/`, body }).then(() => {
      setPanel("");
      if (done) toast({ message: done, onAction: () => void undo(action) });
    }, () => undefined); // A failure shows through act.isError.
  const deadline = (status: "done" | "not_applicable", message: string) =>
    act.mutateAsync({ path: `deadlines/${step.deadline_id}/`, method: "PATCH", body: { status, ...(status === "not_applicable" ? { status_reason: "Not needed" } : {}) } }).then(() => {
      // A date the AI suggested that nobody needs is kept as a report, so its suggestions improve.
      if (status === "not_applicable" && step.why?.origin === "ai") void sendReport(project.id, "due_date_not_applicable", step.deadline_id!, { comment: "", escalate: false }).catch(() => undefined);
      toast({ message, onAction: () => act.mutate({ path: `deadlines/${step.deadline_id}/`, method: "PATCH", body: { status: "open" } }) });
    }, () => undefined);

  if (step.kind === "card") return <SuggestionCard card={step.card!} here />;
  if (step.kind === "is_payment") return <IsPayment step={step} home={home} />;
  if (step.kind === "is_variation") return <IsVariation step={step} home={home} />;
  if (step.kind === "rejected" || step.kind === "in_dispute") return <DisputeStep step={step} />;
  if (step.kind === "held") return <NextItem title={step.title} text={step.text} actions={<><Link className="btn btn-primary" to={step.link!}>Open it</Link><LookedAt itemId={step.item_id!} /></>} />;
  if (step.kind === "ai_failed") return <ReadAgain step={step} home={home} />;
  if (step.kind === "contract_date") return <ContractDateCheck rule={step.rule!} />;

  const today = toIso(new Date());
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const noun = KIND_NOUN[(step.document ?? "claim") as keyof typeof KIND_NOUN];
  const progress = step.progress?.state ?? "new";
  const chasing = Boolean(step.chase) && (late || step.reminded);
  const main = (label: string) => (
    <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "main"} onClick={() => toggle("main")}>{label}</button>
  );
  const term = termFor(step);
  const actions = (
    <>
      {step.kind === "write" && progress === "new" && (
        <LoadingButton type="button" className="btn btn-primary" pending={start.isPending} onClick={() => write(step.document!)}>Write the {noun}</LoadingButton>
      )}
      {step.kind === "write" && progress === "draft" && <Link className="btn btn-primary" to={`/drafts/${step.progress!.draft_id}`}>Continue the {step.document === "suspension" || step.document === "termination" ? "draft" : noun}</Link>}
      {step.kind === "write" && progress === "published" && (
        <>
          {main("I've sent it")}
          <Link className="btn" to={`/published/${step.progress!.publication_id}`}>Open the {noun}</Link>
        </>
      )}
      {step.kind === "want_claim" && (
        <>
          <button type="button" className="btn btn-primary" onClick={() => issue("claim", { wants_claim: true })}>Yes</button>
          <button type="button" className="btn" onClick={() => issue("claim", { wants_claim: false }, "No claim needed. The notice stays on record.")}>No claim needed</button>
        </>
      )}
      {chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "outcome" && main("They've replied")}
      {step.kind === "answer" && main("It's answered")}
      {!chasing && <ChaseButton step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "aware" && <button type="button" className="btn" onClick={() => issue("aware", { on_date: step.aware_on })}>Yes</button>}
      {step.kind === "due" && <button type="button" className="btn btn-primary" onClick={() => deadline("done", `Done: ${step.title}`)}>Mark as done</button>}
      {step.kind === "close" && <button type="button" className="btn" onClick={onClose}>Yes, close it</button>}
      {step.kind === "aware" && <button type="button" className="btn" aria-expanded={panel === "aware"} onClick={() => toggle("aware")}>No, change it</button>}
    </>
  );
  const more = [
    ...remindOption(step, toggle),
    ...option(step.can_end_effects, "The effects have ended", "Records the day it stopped costing you time or money. Your final claim is counted from it.", () => toggle("end")),
    ...option(step.deadline_id, "Change date", "Sets this due date by hand.", () => toggle("date")),
    ...(step.decline ? [{ label: step.decline.label, says: step.progress?.draft_id ? "Takes this off What's next. The draft is kept." : "Takes this off What's next. You can undo it.", onSelect: () => void issue(step.decline!.action, step.decline!.body, "Marked as not needed.") }] : []),
    ...option(step.kind === "due", "Not needed", "Takes this date off What's next and the Calendar. You can undo it.", () => void deadline("not_applicable", "Marked as not needed.")),
  ];
  return (
    <NextItem title={nextTitle(step)} text={step.text} late={late} holder={step.holder} help={term && <Term name={term} />} why={step.why && { open: panel === "why", toggle: () => toggle("why") }} actions={actions} more={more}>
      <OwnDates step={step} />
      <ChasePanels step={step} panel={panel} onDone={() => setPanel("")} />
      {panel === "why" && step.why && <WhyDue why={step.why} deadlineId={step.deadline_id} />}
      {panel === "date" && step.deadline_id && <ChangeDate deadlineId={step.deadline_id} date={step.due_date!} counted={step.date_changed ? step.why?.due ?? null : null} onDone={() => setPanel("")} />}
      {panel === "aware" && <DateForm label="Became aware on" initial={step.aware_on ?? today} save="Save" pending={act.isPending} onSave={(day) => issue("aware", { on_date: day })} />}
      {panel === "end" && (
        <DateForm label="Effects ended on" initial={today} save="Save" pending={act.isPending}
          onSave={(day) => act.mutate({ path: `${home}/milestones/`, body: { kind: "effects_ended", on_date: day } }, { onSuccess: () => setPanel("") })} />
      )}
      {panel === "main" && step.kind === "write" && <MarkSentForm home={home} publicationId={step.progress!.publication_id!} onDone={() => setPanel("")} />}
      {panel === "main" && step.kind === "answer" && <DateForm label="Answered on" initial={today} save="Save" pending={act.isPending} onSave={(day) => issue("answer", { on_date: day }, "Answered.")} />}
      {panel === "main" && step.kind === "outcome" && (
        <div className="next-actions" role="group" aria-label="What did they say?">
          <button type="button" className="btn" aria-expanded={reply === "agreed"} onClick={() => setReply("agreed")}>They agreed all or part of it</button>
          <button type="button" className="btn" aria-expanded={reply === "rejected"} onClick={() => setReply("rejected")}>They rejected it</button>
          <button type="button" className="btn btn-quiet" onClick={() => issue("settle", { outcome: "dropped" }, "Claim dropped.")}>Drop the claim</button>
        </div>
      )}
      {panel === "main" && step.kind === "outcome" && reply === "agreed" && (
        <AgreedForm dated pending={act.isPending} save="That settles it" onSave={(agreed) => issue("settle", { outcome: "claim_agreed", ...agreed }, "Claim agreed.")} onReject={(agreed) => issue("reject", agreed)} />
      )}
      {panel === "main" && step.kind === "outcome" && reply === "rejected" && (
        <DateForm label="They rejected it on" initial={today} save="Save" pending={act.isPending} onSave={(day) => issue("reject", { on_date: day })} />
      )}
      {(act.isError || start.isError) && <Failed error={act.error ?? start.error} />}
    </NextItem>
  );
}

/** Something settled on this event: how it ended, what was won and where that money went. */
export function SettledLine({ row }: { row: SettledRow }) {
  const project = useProject();
  const [changing, setChanging] = useState(false);
  const act = useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) => sendJson(projectPath(project.id, `issues/${row.issue_id}/${action}/`), "POST", body ?? {}));
  const { agreed } = row;
  return (
    <div className="small quiet settled-line">
      {row.label}{row.on && `, ${dayLabel(row.on)}`}{agreed?.words && `: ${agreed.words}`}.{" "}
      {agreed?.asked_for_in && <><Link to={`/payments?payment=${agreed.asked_for_in.id}`}>Asked for in {agreed.asked_for_in.month}'s IPA</Link>.{" "}</>}
      {agreed && <><button type="button" className="linklike" aria-expanded={changing} onClick={() => setChanging(!changing)}>{agreed.words ? "Change" : "Add what was agreed"}</button>{" "}</>}
      <button type="button" className="linklike" onClick={() => act.mutate({ action: "reopen" })}>Reopen</button>
      {changing && agreed && <AgreedForm start={agreed} save="Save" pending={act.isPending} onSave={(body) => act.mutate({ action: "agreed", body }, { onSuccess: () => setChanging(false) })} />}
      {act.isError && <Failed error={act.error} />}
    </div>
  );
}

/** What this event needs now, most urgent first. Under it, what's already decided or settled, in case it needs changing. */
export function EventNext({ event, onClose }: { event: EventDetail; onClose: () => void }) {
  const { id: eventId, variation } = event;
  const project = useProject();
  const found = useEventNext(project.id, eventId);
  if (found.isError) return <Failed error={found.error} />;
  const settled = found.data?.settled ?? [];
  return (
    <div className="stack">
      <NextBox empty={found.isPending ? "Checking what this event needs…" : NOTHING_NEXT}>
        {(found.data?.items ?? []).map((step) => isEarlyStep(step) ? <EarlyStep key={step.id} step={step} eventId={eventId} /> : variation && isVariationStep(step)
          ? <VariationNextStep key={step.id} step={step} eventId={eventId} variation={variation} />
          : <Step key={step.id} step={step} home={`events/${eventId}`} onClose={onClose} />)}
      </NextBox>
      {event.status === "open" && <TurnedDown event={event} />}
      {variation && <Decided eventId={eventId} variation={variation} />}
      {settled.map((row) => <SettledLine key={row.issue_id} row={row} />)}
    </div>
  );
}
