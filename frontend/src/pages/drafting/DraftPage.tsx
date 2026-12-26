import { useState } from "react";
import { useParams } from "react-router-dom";
import { projectPath, useDraft, useProjectMutation } from "../../api/queries";
import type { Draft, EventRef } from "../../api/types";
import { Breadcrumbs } from "../../app/Breadcrumbs";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { api, sendJson } from "../../lib/api";
import { CommentsPanel } from "./CommentsPanel";
import { useApproval } from "./ApprovalDialog";
import { DraftText } from "./DraftText";
import { FactList } from "./FactList";
import { PublishPanel } from "./PublishPanel";
import { StrongerPanel } from "./StrongerPanel";
import { WritingThread } from "./WritingThread";

export const KIND_LABEL = {
  notice: "Notice", claim: "Claim", rfi: "RFI", response: "Response", suspension: "Notice of suspension", termination: "Notice of termination",
  price: "Price and time", confirmation: "Confirmation of an instruction",
} as const;
// The same, mid-sentence.
export const KIND_NOUN = {
  notice: "notice", claim: "claim", rfi: "RFI", response: "response", suspension: "notice of suspension", termination: "notice of termination",
  price: "price", confirmation: "confirmation",
} as const;

/** Shown on the drafting pages of the two notices that can end a working relationship. */
export const SERIOUS = "This can have serious consequences. Get legal advice before sending.";

/** Where a document belongs: its event, payment or variation. */
export function homeOf(home: EventRef) {
  if (home.variation_id) return { list: { label: "Variations", to: "/variations" }, page: { label: home.title, to: `/variations/${home.variation_id}` } };
  return home.payment_id
    ? { list: { label: "Payments", to: "/payments" }, page: { label: home.title, to: `/payments?payment=${home.payment_id}` } }
    : { list: { label: "Events", to: "/events" }, page: { label: home.title, to: `/events/${home.id}` } };
}

function homeCrumbs(draft: Draft) {
  if (draft.event) {
    const { list, page } = homeOf(draft.event);
    return [list, page];
  }
  return [{ label: "Inbox", to: "/" }, { label: draft.item!.title, to: `/?item=${draft.item!.id}` }];
}

/** Mark as follow-up, for responses. The AI suggests ticking it when the email chases something unanswered. */
function FollowUp({ draft, path }: { draft: Draft; path: string }) {
  const project = useProject();
  const save = useProjectMutation(project.id, (follow_up: boolean) => sendJson<Draft>(path, "PATCH", { follow_up }));
  return (
    <div className="stack">
      <label className="row">
        <input type="checkbox" checked={draft.follow_up} disabled={save.isPending} onChange={(event) => save.mutate(event.target.checked)} />
        Mark as follow-up
      </label>
      {draft.follow_up_suggested && !draft.follow_up && <p className="quiet small">The AI suggests ticking this: the email chases something unanswered.</p>}
      {save.isError && <Failed error={save.error} />}
    </div>
  );
}

/** The page shared by claims, RFIs and email responses: the AI drafts, the author steers, Threadline never sends. */
export function DraftPage() {
  const project = useProject();
  const toast = useToast();
  const { draftId = "" } = useParams();
  const [viewing, setViewing] = useState<number | null>(null);
  const query = useDraft(project.id, draftId, viewing);
  const path = (suffix = "") => projectPath(project.id, `drafts/${draftId}/${suffix}`);

  const reject = useProjectMutation(project.id, ({ key, rejected }: { key: string; rejected: boolean }) =>
    sendJson<Draft>(path(`facts/${key}/`), "POST", { rejected }),
  );
  const addComment = useProjectMutation(project.id, (text: string) => sendJson<Draft>(path("comments/"), "POST", { text }));
  const upload = useProjectMutation(project.id, ({ file, keepPrivate }: { file: File; keepPrivate: boolean }) => {
    const form = new FormData();
    form.append("file", file);
    form.append("keep_private", keepPrivate ? "true" : "false");
    return api<Draft>(path("uploads/"), { method: "POST", body: form });
  });
  const remove = useProjectMutation(project.id, (commentId: string) => sendJson<Draft>(path(`comments/${commentId}/`), "DELETE"));
  const redraft = useProjectMutation(project.id, () => sendJson<Draft>(path("redraft/"), "POST"));
  const stronger = useProjectMutation(project.id, () => sendJson<Draft>(path("stronger/"), "POST"));

  // Copy text goes through the server, which asks for approval first when the draft uses internal content.
  const copy = useApproval(path("approval/"), false);
  const [copyError, setCopyError] = useState<unknown>(null);
  const copyText = async () => {
    setCopyError(null);
    const { text } = await api<{ text: string }>(path("copy/"));
    await navigator.clipboard.writeText(text);
    toast({ message: "Copied. Threadline never sends anything." });
  };

  // Rejecting greys out every sentence using the fact, and the toast offers a quick undo.
  const onReject = (key: string, rejected: boolean) =>
    reject.mutate({ key, rejected }, {
      onSuccess: () => {
        if (rejected) toast({ message: `Rejected ${key}.`, actionLabel: "Undo", onAction: () => reject.mutate({ key, rejected: false }) });
      },
    });

  if (query.isPending) return <Loading />;
  if (query.isError) return <Failed error={query.error} />;
  const draft = query.data;
  const latest = viewing === null || viewing === draft.latest;
  // While the AI writes, every change is paused. The status comes from the server, so this survives a refresh.
  const locked = draft.status === "writing";
  // The facts this version uses, then every rejected fact, so a rejection can be undone after any redraft, and any
  // fact restored since this version, so it can be rejected again before the redraft that would use it.
  const used = (key: string) => Boolean(draft.version?.sections.some((s) => s.sentences.some((x) => x.facts.includes(key))));
  const restored = new Set((draft.version?.rejected_facts ?? []).filter((key) => draft.facts[key] && !draft.facts[key]!.rejected));
  const all = Object.values(draft.facts);
  const facts = [...all.filter((fact) => used(fact.key)), ...all.filter((fact) => !used(fact.key) && (fact.rejected || restored.has(fact.key)))];

  if (locked && !draft.version) {
    return (
      <div className="draft-page">
        <Breadcrumbs trail={[...homeCrumbs(draft), { label: KIND_LABEL[draft.kind] }]} />
        <WritingThread draft={draft} />
      </div>
    );
  }

  return (
    <div className="draft-page">
      <Breadcrumbs trail={[...homeCrumbs(draft), { label: draft.title || KIND_LABEL[draft.kind] }]} />
      <header className="page-head row">
        <div className="stack">
          <span className="tag">{KIND_LABEL[draft.kind]}</span>
          {(draft.kind === "suspension" || draft.kind === "termination") && <p className="phishing-banner" role="alert">{SERIOUS}</p>}
          <h1>{draft.title || `New ${KIND_NOUN[draft.kind]}`}</h1>
        </div>
        {draft.versions.length > 1 && (
          <label className="field push-right">
            Version
            <select value={viewing ?? draft.latest ?? ""} onChange={(event) => setViewing(Number(event.target.value))}>
              {draft.versions.map((number) => (
                <option key={number} value={number}>Version {number}{number === draft.latest ? " (latest)" : ""}</option>
              ))}
            </select>
          </label>
        )}
      </header>

      {locked && <WritingThread draft={draft} />}
      {draft.status === "failed" && <p role="alert" className="notice">{draft.error || "The draft couldn't be written."}</p>}
      {!latest && <p className="notice">You're looking at an earlier version. Changes apply to the latest one.</p>}

      <div className="draft-layout">
        <div className="stack">
          <DraftText draft={draft} />
          {draft.version?.note && <p className="draft-note" role="note">{draft.version.note}</p>}
          {draft.kind === "response" && draft.version && <FollowUp draft={draft} path={path()} />}
          {draft.version && (
            <div className="row">
              <LoadingButton
                type="button"
                className="btn btn-primary"
                pending={redraft.isPending}
                disabled={locked || !draft.can_redraft || !latest}
                title={draft.can_redraft ? undefined : "Reject a fact or add a comment first."}
                onClick={() => redraft.mutate(undefined)}
              >
                Redraft
              </LoadingButton>
              <button type="button" className="btn" disabled={locked || !latest} onClick={() => void copy.run(copyText).catch(setCopyError)}>
                Copy text
              </button>
              {Boolean(copyError) && <Failed error={copyError} />}
              {copy.dialog}
              {redraft.isError && <Failed error={redraft.error} />}
            </div>
          )}
          {draft.status === "failed" && !draft.version && (
            <div><LoadingButton type="button" className="btn" pending={redraft.isPending} onClick={() => redraft.mutate(undefined)}>Try again</LoadingButton></div>
          )}
          {latest && <CommentsPanel draft={draft} locked={locked} addComment={addComment} upload={upload} remove={remove} />}
        </div>
        <aside className="stack" aria-label="Sources">
          <section className={locked ? "panel is-locked" : "panel"}>
            <h2>Facts used</h2>
            <p className="quiet small">Facts are accepted unless you reject them. Rejected facts stay listed here, and no redraft uses one until you undo it.</p>
            <FactList facts={facts} restored={restored} busy={reject.isPending || !latest || locked} onReject={onReject} />
            {reject.isError && <Failed error={reject.error} />}
          </section>
          {latest && draft.version && <PublishPanel draft={draft} />}
          <StrongerPanel draft={draft} ask={{ mutate: () => stronger.mutate(undefined), isPending: stronger.isPending, error: stronger.error }} />
        </aside>
      </div>
    </div>
  );
}
