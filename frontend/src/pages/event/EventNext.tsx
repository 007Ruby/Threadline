import { useState } from "react";
import { Term } from "../glossary/Term";
import { termFor } from "../glossary/terms";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useEventNext, useProjectMutation } from "../../api/queries";
import type { Draft, NextStep, SettledRow } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { dayLabel, daysUntil, dueWords, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { ContractDateCheck } from "../contractDates/ContractDateCheck";
import { KIND_NOUN } from "../drafting/DraftPage";
import { ChaseButtons, ChasePanels, OwnDates, type ChasePanel } from "../next/Chase";
import { ChangeDate, DateForm, NextBox, NextItem, WhyDue } from "../next/NextBox";
import { sendReport } from "../reports/ReportForm";
import { SuggestionCard } from "../today/SuggestionCard";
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

/** An event that reads like a change to the work: follow it as a variation, or say it really is an event. */
function IsVariation({ step, home }: { step: NextStep; home: string }) {
  const project = useProject();
  const navigate = useNavigate();
  const act = useProjectMutation(project.id, ({ path, body }: { path: string; body: unknown }) => sendJson<{ variation_id?: string }>(projectPath(project.id, `${home}/${path}/`), "POST", body));
  const track = () => act.mutateAsync({ path: "track-as-variation", body: {} }).then(({ variation_id }) => navigate(`/variations/${variation_id}`), () => undefined);
  return (
    <NextItem title={step.title} text={step.text} help={<Term name="variation" />} actions={
      <>
        <button type="button" className="btn btn-primary" disabled={act.isPending} onClick={() => void track()}>Yes, follow it as a variation</button>
        <button type="button" className="btn btn-quiet" disabled={act.isPending} onClick={() => act.mutate({ path: "move-to-payment", body: { stays_event: true } })}>No, it's an event</button>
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
  const [agreeing, setAgreeing] = useState(false);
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
  if (step.kind === "contract_date") return <ContractDateCheck rule={step.rule!} />;

  const today = toIso(new Date());
  const late = Boolean(step.due_date && daysUntil(step.due_date) < 0);
  const noun = KIND_NOUN[(step.document ?? "claim") as keyof typeof KIND_NOUN];
  const progress = step.progress?.state ?? "new";
  const chasing = Boolean(step.chase) && (late || step.reminded);
  const quiet = (label: string, next: Panel) => (
    <button type="button" className="btn btn-quiet" aria-expanded={panel === next} onClick={() => toggle(next)}>{label}</button>
  );
  const main = (label: string) => (
    <button type="button" className={chasing ? "btn" : "btn btn-primary"} aria-expanded={panel === "main"} onClick={() => toggle("main")}>{label}</button>
  );
  const term = termFor(step);
  const actions = (
    <>
      {step.kind === "write" && progress === "new" && (
        <LoadingButton type="button" className="btn btn-primary" pending={start.isPending} onClick={() => write(step.document!)}>Write the {noun}</LoadingButton>
      )}
      {step.kind === "write" && progress === "draft" && <Link className="btn btn-primary" to={`/drafts/${step.progress!.draft_id}`}>Continue the {noun}</Link>}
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
      {chasing && <ChaseButtons step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "outcome" && main(step.disputed ? "It's been decided" : "They've replied")}
      {step.kind === "answer" && main("It's answered")}
      {!chasing && <ChaseButtons step={step} late={late} panel={panel} toggle={toggle} />}
      {step.kind === "aware" && <button type="button" className="btn" onClick={() => issue("aware", { on_date: step.aware_on })}>Yes</button>}
      {step.kind === "due" && <button type="button" className="btn btn-primary" onClick={() => deadline("done", `Done: ${step.title}`)}>Mark as done</button>}
      {step.kind === "close" && <button type="button" className="btn" onClick={onClose}>Yes, close it</button>}
      {step.can_end_effects && quiet("The effects have ended", "end")}
      {step.why && quiet("Why?", "why")}
      {step.deadline_id && quiet("Change date", "date")}
      {step.kind === "aware" && quiet("Change date", "aware")}
      {step.decline && <button type="button" className="btn btn-quiet" onClick={() => issue(step.decline!.action, step.decline!.body, "Marked as not needed.")}>{step.decline.label}</button>}
      {step.kind === "due" && <button type="button" className="btn btn-quiet" onClick={() => deadline("not_applicable", "Marked as not needed.")}>Not needed</button>}
    </>
  );
  return (
    <NextItem title={nextTitle(step)} text={step.text} late={late} holder={step.holder} help={term && <Term name={term} />} actions={actions}>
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
          <button type="button" className="btn" aria-expanded={agreeing} onClick={() => setAgreeing(!agreeing)}>They agreed all or part of it</button>
          {!step.disputed && <button type="button" className="btn" onClick={() => issue("dispute", { on_date: today })}>They rejected it, and we dispute that</button>}
          <button type="button" className="btn" onClick={() => issue("settle", { outcome: "rejection_accepted" }, "Rejection accepted.")}>They rejected it, and we accept that</button>
          <button type="button" className="btn btn-quiet" onClick={() => issue("settle", { outcome: "dropped" }, "Claim dropped.")}>Drop the claim</button>
        </div>
      )}
      {panel === "main" && step.kind === "outcome" && agreeing && (
        <AgreedForm
          pending={act.isPending} save="Accept that"
          onSave={(agreed) => issue("settle", { outcome: "claim_agreed", ...agreed }, "Claim agreed.")}
          onDispute={step.disputed ? undefined : (agreed) => issue("dispute", { on_date: today, ...agreed })}
        />
      )}
      {(act.isError || start.isError) && <Failed error={act.error ?? start.error} />}
    </NextItem>
  );
}

interface Agreed { agreed_days: string | null; agreed_amount: string | null }

/** What the Engineer agreed: time, money or both. Money agreed is then asked for in the next monthly statement. */
function AgreedForm({ start, save, pending, onSave, onDispute }: {
  start?: { days: number | null; amount: number | null }; save: string; pending: boolean; onSave: (agreed: Agreed) => void; onDispute?: ((agreed: Agreed) => void) | undefined;
}) {
  const [days, setDays] = useState(start?.days ? String(start.days) : "");
  const [amount, setAmount] = useState(start?.amount ? String(Number(start.amount)) : "");
  const agreed = { agreed_days: days || null, agreed_amount: amount || null };
  return (
    <form className="next-form" aria-label="What they agreed" onSubmit={(event) => { event.preventDefault(); onSave(agreed); }}>
      <label className="field">Extra days<input type="number" min="0" step="1" value={days} onChange={(event) => setDays(event.target.value)} /></label>
      <label className="field">Amount<input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
      <button type="submit" className="btn btn-primary" disabled={pending}>{save}</button>
      {onDispute && <button type="button" className="btn" disabled={pending || (!days && !amount)} onClick={() => onDispute(agreed)}>Take this, and dispute the rest</button>}
    </form>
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
      {agreed?.asked_for_in && <><Link to={`/payments?payment=${agreed.asked_for_in.id}`}>Asked for in {agreed.asked_for_in.month}'s statement</Link>.{" "}</>}
      {agreed && <><button type="button" className="linklike" aria-expanded={changing} onClick={() => setChanging(!changing)}>{agreed.words ? "Change" : "Add what was agreed"}</button>{" "}</>}
      <button type="button" className="linklike" onClick={() => act.mutate({ action: "reopen" })}>Reopen</button>
      {changing && agreed && <AgreedForm start={agreed} save="Save" pending={act.isPending} onSave={(body) => act.mutate({ action: "agreed", body }, { onSuccess: () => setChanging(false) })} />}
      {act.isError && <Failed error={act.error} />}
    </div>
  );
}

/** What this event needs now, most urgent first. Under it, what's already settled, in case it needs reopening. */
export function EventNext({ eventId, onClose }: { eventId: string; onClose: () => void }) {
  const project = useProject();
  const found = useEventNext(project.id, eventId);
  if (found.isError) return <Failed error={found.error} />;
  const settled = found.data?.settled ?? [];
  return (
    <div className="stack">
      <NextBox empty={found.isPending ? "Checking what this event needs…" : NOTHING_NEXT}>
        {(found.data?.items ?? []).map((step) => <Step key={step.id} step={step} home={`events/${eventId}`} onClose={onClose} />)}
      </NextBox>
      {settled.map((row) => <SettledLine key={row.issue_id} row={row} />)}
    </div>
  );
}
