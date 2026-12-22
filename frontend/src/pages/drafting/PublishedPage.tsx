import { useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { projectPath, useProjectMutation, usePublication } from "../../api/queries";
import type { Publication } from "../../api/types";
import { Breadcrumbs } from "../../app/Breadcrumbs";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { formatDate } from "../../data/dates";
import { api } from "../../lib/api";
import { clauseLink, recordLink } from "../sources/SourceDetails";
import { KIND_LABEL } from "./DraftPage";
import { DownloadClaim } from "./DownloadClaim";

/** The document as finally sent, kept as a shared record on the event. */
function SentVersion({ publication }: { publication: Publication }) {
  const project = useProject();
  const input = useRef<HTMLInputElement>(null);
  const add = useProjectMutation(project.id, (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<Publication>(projectPath(project.id, `published/${publication.id}/sent-version/`), { method: "POST", body: form });
  });
  const eventId = publication.event?.id;
  return (
    <section className="panel" aria-label="Sent version">
      <h2>Sent version</h2>
      {publication.sent_version ? (
        <p>{eventId ? <Link to={recordLink(eventId, publication.sent_version.id)}>{publication.sent_version.title}</Link> : publication.sent_version.title}</p>
      ) : (
        <p className="quiet small">Threadline never sends anything. Once you've sent your final copy, add it here so the event keeps what was sent.</p>
      )}
      {publication.mine && (
        <div className="row">
          <input ref={input} type="file" className="sr-only" aria-label="Choose the sent version" onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) add.mutate(file);
            event.target.value = "";
          }} />
          <LoadingButton type="button" className="btn" pending={add.isPending} onClick={() => input.current?.click()}>
            {publication.sent_version ? "Replace the sent version" : "Add the sent version"}
          </LoadingButton>
        </div>
      )}
      {add.isError && <Failed error={add.error} />}
    </section>
  );
}

/** A published claim, RFI or response: fixed text, readable by everyone on the project. */
export function PublishedPage() {
  const project = useProject();
  const { publicationId = "" } = useParams();
  const query = usePublication(project.id, publicationId);
  if (query.isPending) return <Loading />;
  if (query.isError) return <Failed error={query.error} />;
  const publication = query.data;
  const facts = publication.facts ?? {};
  return (
    <div className="draft-page">
      <Breadcrumbs trail={[
        ...(publication.event ? [{ label: "Events", to: "/events" }, { label: publication.event.title, to: `/events/${publication.event.id}` }] : []),
        { label: `${publication.title} (published version ${publication.number})` },
      ]} />
      <header className="page-head stack">
        <span className="tag">{KIND_LABEL[publication.kind]}, published</span>
        <h1>{publication.title}</h1>
        <p className="quiet">
          Published version {publication.number} by {publication.published_by}, {formatDate(publication.published_at.slice(0, 10))}.
          {!publication.latest && " A later version has been published since."}
          {publication.draft_id && <> <Link to={`/drafts/${publication.draft_id}`}>Open your draft</Link></>}
        </p>
      </header>
      <div className="draft-layout">
        <article className="draft-text" aria-label="Published text">
          {(publication.sections ?? []).map((section, index) => (
            <section key={index} className="draft-section">
              {section.heading && <h3>{section.heading}</h3>}
              <p>
                {section.sentences.map((sentence) => (
                  <span key={sentence.id} className="sentence">
                    {sentence.text}
                    {sentence.facts.map((key) => <a key={key} className="fact-chip" href={`#fact-${key}`} aria-label={`Fact ${key}`}>{key}</a>)}{" "}
                  </span>
                ))}
              </p>
            </section>
          ))}
        </article>
        <aside className="stack">
          <section className="panel">
            <h2>Sources</h2>
            <ol className="fact-list" aria-label="Facts">
              {Object.entries(facts).map(([key, fact]) => (
                <li key={key} id={`fact-${key}`} className="fact" tabIndex={-1}>
                  <div className="row"><span className="fact-key">{key}</span><span>{fact.statement}</span></div>
                  <blockquote className="fact-quote">“{fact.quote}”</blockquote>
                  <span className="small">
                    {fact.record && publication.event ? <Link to={recordLink(publication.event.id, fact.record.id)}>{fact.record.title}</Link>
                      : fact.record ? fact.record.title
                      : fact.clause ? <Link to={clauseLink(fact.clause.chunk_id, fact.quote)}>{fact.clause.label}</Link>
                      : "The author's comment"}
                  </span>
                </li>
              ))}
            </ol>
          </section>
          {publication.kind !== "response" && (
            <section className="panel" aria-label="Download">
              <h2>Download</h2>
              <DownloadClaim publicationId={publication.id} kind={publication.kind} />
            </section>
          )}
          <SentVersion publication={publication} />
        </aside>
      </div>
    </div>
  );
}
