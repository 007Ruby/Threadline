import { useEffect, useState, type ReactNode } from "react";
import { projectPath, useDraft, useDrafts, useProjectMutation } from "../../api/queries";
import type { Draft, PublishedDocument, SourceRef } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";

const KIND = { claim: "Claim", rfi: "RFI" } as const;

/** A draft or published body, with each [S1] citation as a link to its record. */
function Cited({ body, sources, onShowRecord }: { body: string; sources: Record<string, SourceRef>; onShowRecord: (id: string) => void }) {
  const parts: ReactNode[] = body.split(/(\[S\d+\])/).map((part, index) => {
    const source = /^\[(S\d+)\]$/.exec(part)?.[1];
    const found = source ? sources[source] : undefined;
    if (!found || !found.title) return part;
    return (
      <button key={index} type="button" className="cite" title={found.title} onClick={() => onShowRecord(found.id)}>{part}</button>
    );
  });
  return <p className="prewrap">{parts}</p>;
}

function Published({ document, onShowRecord }: { document: PublishedDocument; onShowRecord: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const [latest, ...older] = document.versions;
  if (!latest) return null;
  return (
    <li className="fact">
      <div className="fact-main">
        <span className="tag">{KIND[latest.kind]}</span>
        <span className="fact-label">{document.title}</span>
        <span className="small quiet">v{latest.version} · published {formatDate(latest.published_at.slice(0, 10))} by {latest.published_by}</span>
        <button type="button" className="linklike small" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide" : "Read"}</button>
      </div>
      {open && <Cited body={latest.body} sources={latest.sources} onShowRecord={onShowRecord} />}
      {open && older.length > 0 && (
        <details>
          <summary className="small">Earlier versions</summary>
          {older.map((version) => (
            <div key={version.version}>
              <p className="small quiet">v{version.version} · published {formatDate(version.published_at.slice(0, 10))} by {version.published_by}</p>
              <Cited body={version.body} sources={version.sources} onShowRecord={onShowRecord} />
            </div>
          ))}
        </details>
      )}
    </li>
  );
}

function DraftEditor({ draftId, onClose, onShowRecord }: { draftId: string; onClose: () => void; onShowRecord: (id: string) => void }) {
  const project = useProject();
  const toast = useToast();
  const query = useDraft(project.id, draftId);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const loaded = query.data;
  useEffect(() => {
    if (loaded) {
      setTitle(loaded.title);
      setBody(loaded.body);
    }
  }, [loaded?.id, loaded?.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  const path = projectPath(project.id, `drafts/${draftId}/`);
  const save = useProjectMutation(project.id, () => sendJson<Draft>(path, "PATCH", { title, body }));
  const publish = useProjectMutation(project.id, async () => {
    await sendJson(path, "PATCH", { title, body });
    return sendJson<{ published_version: number }>(`${path}publish/`, "POST");
  });
  const remove = useProjectMutation(project.id, () => sendJson(path, "DELETE"));
  if (!loaded) return query.isError ? <Failed error={query.error} /> : null;
  const problems = loaded.problems ?? [];
  return (
    <div className="draft-editor" aria-label="Draft">
      <p className="small quiet">
        Only you can see this draft until you publish it. The AI writes drafts from shared records only, and publishing
        checks that nothing comes from anyone's private records.
      </p>
      <label className="field">Title<input value={title} onChange={(change) => setTitle(change.target.value)} /></label>
      <label className="field">
        Text (cite records as [S1], [S2]…)
        <textarea rows={12} value={body} onChange={(change) => setBody(change.target.value)} />
      </label>
      {Object.keys(loaded.sources).length > 0 && (
        <p className="small quiet">
          Records you can cite:{" "}
          {Object.entries(loaded.sources).filter(([, source]) => source.title).map(([key, source]) => (
            <button key={key} type="button" className="linklike small" onClick={() => onShowRecord(source.id)}>[{key}] {source.title}</button>
          ))}
        </p>
      )}
      {problems.length > 0 && (
        <div className="duplicate-note" role="note">
          <strong>Before you can publish:</strong>
          <ul>{problems.map((problem) => <li key={problem}>{problem}</li>)}</ul>
        </div>
      )}
      {(save.isError || publish.isError || remove.isError) && <Failed error={(publish.error ?? save.error ?? remove.error) as Error} />}
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={publish.isPending}
          onClick={() => publish.mutate(undefined, { onSuccess: (result) => toast({ message: `Published version ${result.published_version}. Everyone on the project can see it.` }) })}>
          Publish to the event
        </LoadingButton>
        <LoadingButton type="button" className="btn" pending={save.isPending} onClick={() => save.mutate(undefined, { onSuccess: () => toast({ message: "Draft saved." }) })}>
          Save draft
        </LoadingButton>
        <button type="button" className="btn btn-quiet" onClick={onClose}>Close</button>
        <button type="button" className="btn btn-quiet push-right" onClick={() => remove.mutate(undefined, { onSuccess: onClose })}>Delete draft</button>
      </div>
    </div>
  );
}

/** Claims and RFIs: your private drafts, and the versions published to the event for everyone. */
export function DocumentsPanel({ eventId, published, readOnly, onShowRecord }: {
  eventId: string; published: PublishedDocument[]; readOnly: boolean; onShowRecord: (id: string) => void;
}) {
  const project = useProject();
  const drafts = useDrafts(project.id, eventId);
  const [openId, setOpenId] = useState<string | null>(null);
  const write = useProjectMutation(project.id, (kind: "claim" | "rfi") =>
    sendJson<Draft>(projectPath(project.id, `events/${eventId}/drafts/`), "POST", { kind, write: true }),
  );
  const start = (kind: "claim" | "rfi") => write.mutate(kind, { onSuccess: (draft) => setOpenId(draft.id) });
  const mine = drafts.data ?? [];

  return (
    <section className="evidence" aria-label="Claims and RFIs">
      <div className="fact-head">
        <div>
          <h2>Claims and RFIs</h2>
          <p className="quiet small">Drafts are yours alone. Published versions are fixed and shared with the project.</p>
        </div>
        {!readOnly && (
          <div className="row">
            <LoadingButton type="button" className="btn" pending={write.isPending && write.variables === "claim"} onClick={() => start("claim")}>Draft a claim</LoadingButton>
            <LoadingButton type="button" className="btn" pending={write.isPending && write.variables === "rfi"} onClick={() => start("rfi")}>Draft an RFI</LoadingButton>
          </div>
        )}
      </div>
      {write.isError && <Failed error={write.error} />}
      {published.length > 0 && (
        <ul className="facts" aria-label="Published">{published.map((doc) => <Published key={doc.id} document={doc} onShowRecord={onShowRecord} />)}</ul>
      )}
      {!readOnly && mine.length > 0 && (
        <ul className="facts" aria-label="Your drafts">
          {mine.map((draft) => (
            <li key={draft.id} className="fact fact-suggested">
              <div className="fact-main">
                <span className="tag tag-private">🔒 Your draft</span>
                <span className="fact-label">{draft.title}</span>
                {draft.versions > 0 && <span className="small quiet">published {draft.versions} {draft.versions === 1 ? "time" : "times"}</span>}
                <button type="button" className="linklike small" onClick={() => setOpenId(openId === draft.id ? null : draft.id)}>
                  {openId === draft.id ? "Close" : "Open"}
                </button>
              </div>
              {openId === draft.id && <DraftEditor draftId={draft.id} onClose={() => setOpenId(null)} onShowRecord={onShowRecord} />}
            </li>
          ))}
        </ul>
      )}
      {published.length === 0 && mine.length === 0 && <p className="quiet small">Nothing drafted or published yet.</p>}
    </section>
  );
}
