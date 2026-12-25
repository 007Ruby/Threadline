import { useState } from "react";
import { projectPath, useEventIssues, useProjectMutation } from "../../api/queries";
import type { Issue } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { formatDate, timeLeft, toIso } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { ContractDateCheck } from "../contractDates/ContractDateCheck";

/** The steps as a line: done, current, still to come. */
function ProgressLine({ issue }: { issue: Issue }) {
  return (
    <ol className="progress-line" aria-label={`${issue.kind_label} progress`}>
      {issue.steps.map((step) => (
        <li key={step.key} className={step.current ? "is-current" : step.done ? "is-done" : ""} aria-current={step.current ? "step" : undefined}>
          {step.label}
        </li>
      ))}
    </ol>
  );
}

function useIssueAction(issueId: string) {
  const project = useProject();
  return useProjectMutation(project.id, ({ action, body }: { action: string; body?: unknown }) =>
    sendJson(projectPath(project.id, `issues/${issueId}/${action}/`), "POST", body ?? {}),
  );
}

/** When the contractor became aware: guessed from the first record until someone confirms it. */
function Awareness({ issue }: { issue: Issue }) {
  const act = useIssueAction(issue.id);
  const [changing, setChanging] = useState(false);
  const [onDate, setOnDate] = useState(issue.aware_on ?? toIso(new Date()));
  if (issue.aware_confirmed && !changing) {
    return (
      <p className="small">
        Became aware {formatDate(issue.aware_on!)}. <button type="button" className="linklike" onClick={() => setChanging(true)}>Change</button>
      </p>
    );
  }
  return (
    <div className="row small">
      {!changing && issue.aware_on ? <span>Became aware on {formatDate(issue.aware_on)}, the date of the first record?</span> : (
        <label className="field">Became aware on<input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} /></label>
      )}
      <button type="button" className="btn" onClick={() => act.mutate({ action: "aware", body: { on_date: changing || !issue.aware_on ? onDate : issue.aware_on } }, { onSuccess: () => setChanging(false) })}>
        {changing || !issue.aware_on ? "Save" : "Yes"}
      </button>
      {!changing && issue.aware_on && <button type="button" className="btn btn-quiet" onClick={() => setChanging(true)}>Change</button>}
      {act.isError && <Failed error={act.error} />}
    </div>
  );
}

const OUTCOMES = [
  { id: "claim_agreed", label: "Claim agreed" },
  { id: "rejection_accepted", label: "Rejection accepted" },
  { id: "dropped", label: "Dropped" },
];

/** While the effects continue: record the day they ended, which starts the final claim's due date. */
function EffectsEnded({ eventId }: { eventId: string }) {
  const project = useProject();
  const [onDate, setOnDate] = useState(toIso(new Date()));
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, `events/${eventId}/milestones/`), "POST", { kind: "effects_ended", on_date: onDate }),
  );
  return (
    <div className="row">
      <label className="field">Effects ended on<input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} /></label>
      <button type="button" className="btn" onClick={() => add.mutate(undefined)}>Record that the effects ended</button>
      {add.isError && <Failed error={add.error} />}
    </div>
  );
}

function NextStep({ issue, eventId }: { issue: Issue; eventId: string }) {
  const act = useIssueAction(issue.id);
  const today = toIso(new Date());
  const [answeredOn, setAnsweredOn] = useState(today);
  const run = (action: string, body?: unknown) => act.mutate({ action, body });
  return (
    <div className="stack">
      <p className="next-step"><strong>{issue.next_step}</strong></p>
      {issue.stage === "want_claim" && (
        <div className="row">
          <button type="button" className="btn btn-primary" onClick={() => run("claim", { wants_claim: true })}>Yes, claim</button>
          <button type="button" className="btn" onClick={() => run("claim", { wants_claim: false })}>No claim needed</button>
        </div>
      )}
      {issue.kind === "notice" && issue.stage === "reply" && (
        <div className="row">
          {OUTCOMES.map((outcome) => <button key={outcome.id} type="button" className="btn" onClick={() => run("settle", { outcome: outcome.id })}>{outcome.label}</button>)}
          {!issue.rejection_disputed && <button type="button" className="btn" onClick={() => run("dispute", { on_date: today })}>Rejected, and we dispute it</button>}
        </div>
      )}
      {issue.rejection_disputed && issue.stage !== "settled" && <p className="small">The rejection is disputed, so this stays open.</p>}
      {issue.stage === "interim" && <EffectsEnded eventId={eventId} />}
      {issue.countdown_ends && issue.stage === "countdown" && <p className="small">The notice period ends {formatDate(issue.countdown_ends)}.</p>}
      {issue.stage === "countdown" && <button type="button" className="btn" onClick={() => run("fixed")}>It's been fixed</button>}
      {issue.stage === "check" && (
        <div className="row">
          <button type="button" className="btn" onClick={() => run("fixed")}>Yes, it's fixed</button>
          <button type="button" className="btn" onClick={() => run("not-fixed")}>No, it isn't fixed</button>
        </div>
      )}
      {issue.effects_ended_on && <p className="small">Effects ended {formatDate(issue.effects_ended_on)}.</p>}
      {issue.kind === "question" && issue.stage === "reply" && (
        <div className="row">
          <label className="field">Answered on<input type="date" value={answeredOn} onChange={(event) => setAnsweredOn(event.target.value)} /></label>
          <button type="button" className="btn btn-primary" onClick={() => run("answer", { on_date: answeredOn })}>It's answered</button>
        </div>
      )}
      {issue.stage === "settled" && (
        <div className="row small">
          <span>{issue.settled_by && `By ${issue.settled_by}`}{issue.settled_on && ` on ${formatDate(issue.settled_on)}`}.</span>
          <button type="button" className="btn" onClick={() => run("reopen")}>Reopen</button>
        </div>
      )}
      {act.isError && <Failed error={act.error} />}
    </div>
  );
}

function IssueCard({ issue, eventId }: { issue: Issue; eventId: string }) {
  const open = issue.due.filter((due) => due.status === "open" && due.due_date);
  return (
    <article className="issue-card" aria-label={issue.kind_label}>
      <h3>{issue.kind_label}</h3>
      <ProgressLine issue={issue} />
      <NextStep issue={issue} eventId={eventId} />
      {issue.kind === "notice" && issue.stage !== "settled" && <Awareness issue={issue} />}
      {issue.rule_needed && <ContractDateCheck rule={issue.rule_needed} />}
      {open.length > 0 && (
        <ul className="small">
          {open.map((due) => (
            <li key={due.id}>{due.action}: {formatDate(due.due_date!)} <span className={`next-due-${timeLeft(due.due_date!).urgency}`}>{timeLeft(due.due_date!).text}</span></li>
          ))}
        </ul>
      )}
    </article>
  );
}

/** The event's issues, next step first, with the question to close the event once every issue is settled. */
export function Issues({ eventId, eventOpen, onClose }: { eventId: string; eventOpen: boolean; onClose: () => void }) {
  const project = useProject();
  const found = useEventIssues(project.id, eventId);
  const start = useProjectMutation(project.id, (kind: "notice" | "question") => sendJson(projectPath(project.id, `events/${eventId}/issues/`), "POST", { kind }));
  const list = found.data?.issues ?? [];
  const openNotice = list.some((issue) => issue.kind === "notice" && issue.stage !== "settled");
  return (
    <section className="stack issues" aria-label="Issues">
      <h2>Issues</h2>
      {found.isError && <Failed error={found.error} />}
      {found.data?.all_settled && eventOpen && (
        <div className="notice notice-ok row" role="status">
          <span>Every issue here is settled. Close this event?</span>
          <button type="button" className="btn btn-primary" onClick={onClose}>Close event</button>
        </div>
      )}
      {list.length === 0 && <p className="quiet small">Nothing tracked yet. An issue starts when you write a notice or RFI, or start one here.</p>}
      {list.map((issue) => <IssueCard key={issue.id} issue={issue} eventId={eventId} />)}
      <div className="row small">
        {!openNotice && <button type="button" className="btn btn-quiet" onClick={() => start.mutate("notice")}>Track a notice and claim</button>}
        <button type="button" className="btn btn-quiet" onClick={() => start.mutate("question")}>Track a question</button>
      </div>
      {start.isError && <Failed error={start.error} />}
    </section>
  );
}
