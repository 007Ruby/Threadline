import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { projectPath, useBrief, useEvents, useItems, usePayments, useVariations, useProjectMutation } from "../api/queries";
import { Attachments } from "./inbox/Attachments";
import { ResponseActions } from "./inbox/ResponseActions";
import { NoProject } from "./inbox/NoProject";
import { ProjectMove } from "./inbox/ProjectMove";
import { References } from "../app/References";
import { ItemPlacement, filedEvents, suggestedEvents, type PlacementCommands } from "./inbox/ItemPlacement";
import type { InboxTab, Item } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { LoadingButton } from "../app/LoadingButton";
import { Segmented } from "../app/Segmented";
import { Failed, Loading } from "../app/Status";
import { formatDate, toIso } from "../data/dates";
import { sendJson } from "../lib/api";

const TABS: { id: InboxTab; label: string }[] = [
  { id: "choose_project", label: "Choose a project" },
  { id: "action", label: "Action required" },
  { id: "filed", label: "Filed" },
  { id: "not_relevant", label: "Not relevant" },
  { id: "you", label: "You" },
];

// Waiting for a decision: not filed and not set aside. In the You tab this applies to your own emails too.
const undecided = (item: Item) => !item.event_id && !item.not_relevant && item.tab !== "not_relevant";

function rowTag(item: Item): { text: string; suggested: boolean; danger?: boolean } {
  if (item.suspicious_reason) return { text: "Looks like phishing", suggested: false, danger: true };
  const filed = filedEvents(item);
  if (filed.length) return { text: filed.length > 1 ? `${filed[0]!.title} +${filed.length - 1}` : filed[0]!.title, suggested: false };
  if (undecided(item) && item.suggestion?.type === "existing_event") {
    const events = suggestedEvents(item.suggestion);
    const extra = events.length > 1 ? ` +${events.length - 1}` : "";
    return { text: `Suggested: ${events[0]?.title ?? item.suggestion.event_title}${extra}`, suggested: true };
  }
  if (undecided(item) && item.suggestion?.type === "new_event") return { text: "Suggested new event", suggested: true };
  return { text: item.tab === "not_relevant" || item.not_relevant ? "Not relevant" : "Not filed yet", suggested: false };
}

// The name before the address, so the list reads like a mail app.
function senderName(item: Item) {
  if (!item.email) return "Manual record";
  if (item.email.direction === "sent") return `To ${item.email.to[0]?.replace(/\s*<.*>/, "") || "no one"}`;
  return item.email.from.replace(/\s*<.*>/, "") || item.email.from;
}

// Keys typed into a field, or with a modifier, belong to that field or the browser, not to shortcuts.
function isTyping(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null;
  if (event.metaKey || event.ctrlKey || event.altKey) return true;
  return Boolean(target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)));
}

function EmailMeta({ item }: { item: Item }) {
  if (!item.email) return <p className="quiet small">Manual record · {formatDate(item.occurred_on)}</p>;
  const { direction, from, to, cc } = item.email;
  return (
    <div className="reader-meta">
      <p className="quiet small">
        {direction === "sent" ? "Sent" : "Received"} from {from} to {[...to, ...cc].join(", ") || "no listed recipients"} · {formatDate(item.occurred_on)}
      </p>
      <Attachments item={item} />
    </div>
  );
}

function AddItemForm({ onDone }: { onDone: () => void }) {
  const project = useProject();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [occurredOn, setOccurredOn] = useState(toIso(new Date()));
  const add = useProjectMutation(project.id, () =>
    sendJson(projectPath(project.id, "items/"), "POST", { title: title.trim(), body, occurred_on: occurredOn }),
  );
  return (
    <form
      className="panel add-form"
      aria-label="Add a record"
      onSubmit={(event) => {
        event.preventDefault();
        add.mutate(undefined, { onSuccess: onDone });
      }}
    >
      <h2>Add a record</h2>
      <p className="quiet small">For anything that didn't arrive by email: a site note, a phone call, a photo's description.</p>
      <label className="field">Title<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <label className="field">Details<textarea rows={3} value={body} onChange={(event) => setBody(event.target.value)} /></label>
      <label className="field">Date it happened<input type="date" value={occurredOn} onChange={(event) => setOccurredOn(event.target.value)} /></label>
      {add.isError && <Failed error={add.error} />}
      <div className="row">
        <LoadingButton type="submit" className="btn btn-primary" pending={add.isPending} disabled={!title.trim() || !occurredOn}>Add record</LoadingButton>
        <button type="button" className="btn btn-quiet" onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

export function InboxPage() {
  const project = useProject();
  const items = useItems(project.id);
  const events = useEvents(project.id);
  const payments = usePayments(project.id);
  const variations = useVariations(project.id);
  const brief = useBrief(project.id);
  const [params] = useSearchParams();
  const linkedId = params.get("item");
  const [chosenTab, setChosenTab] = useState<InboxTab | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(linkedId);
  const [adding, setAdding] = useState(false);
  const commands = useRef<PlacementCommands>({});
  const list = items.data ?? [];
  const linkedItem = list.find((item) => item.id === linkedId);
  // "Choose a project" only shows while something is waiting there.
  const waiting = list.filter((item) => item.tab === "choose_project").length;
  const tabs = TABS.filter(({ id }) => id !== "choose_project" || waiting > 0);
  const tab = chosenTab ?? linkedItem?.tab ?? (waiting > 0 ? "choose_project" : "action");
  const visible = list.filter((item) => item.tab === tab);
  // On a wide screen the first item opens by itself, like a mail app. On a phone the list comes first.
  const wide = typeof window.matchMedia === "function" && window.matchMedia("(min-width: 900px)").matches;
  const selected = visible.find((item) => item.id === selectedId) ?? (wide && selectedId === null ? visible[0] ?? null : null);
  const index = selected ? visible.indexOf(selected) : -1;

  const move = (step: number) => {
    const next = visible[Math.min(Math.max(index + step, 0), visible.length - 1)];
    if (next) setSelectedId(next.id);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event)) return;
      const onRow = (event.target as HTMLElement | null)?.dataset?.row !== undefined;
      if (event.key === "j" || event.key === "ArrowDown") move(1);
      else if (event.key === "k" || event.key === "ArrowUp") move(-1);
      else if (event.key === "n" && commands.current.notRelevant) commands.current.notRelevant();
      // Enter on a button presses that button, except on a list row, where it files the open item.
      else if (event.key === "Enter" && commands.current.file && (onRow || (event.target as HTMLElement).tagName === "BODY")) commands.current.file();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (items.isPending) return <Loading />;
  if (items.isError) return <Failed error={items.error} />;

  const afterDecision = () => {
    // Stay in this tab and open the next item, so the list can be worked through.
    const next = visible[index + 1] ?? visible[index - 1];
    setChosenTab(tab);
    setSelectedId(next && next.id !== selected?.id ? next.id : null);
  };

  return (
    <>
      <div className="page-head">
        <h1>Inbox</h1>
        {brief.data && (
          <p>
            {brief.data.decisions_needed} to sort · {brief.data.new_today} new today · {brief.data.due_soon} due in the next 7 days
          </p>
        )}
      </div>
      <div className="inbox-toolbar">
        <Segmented
          kind="tabs"
          label="Inbox filters"
          value={tab}
          options={tabs.map(({ id, label }) => ({
            id,
            label: <>{label} <span className="quiet">{list.filter((item) => item.tab === id).length}</span></>,
          }))}
          onChange={(id) => {
            setChosenTab(id);
            setSelectedId(null);
          }}
        />
        <button type="button" className="btn push-right" aria-expanded={adding} onClick={() => setAdding(!adding)}>Add a record</button>
      </div>
      {adding && <AddItemForm onDone={() => setAdding(false)} />}
      <div className={["inbox", selected && "has-selection", visible.length === 0 && "is-empty"].filter(Boolean).join(" ")}>
        <ul className="inbox-list" aria-label="Items">
          {visible.length === 0 && (
            <li className="inbox-empty quiet">
              {tab === "action" ? "All sorted. New emails appear here as they arrive." : "Nothing here yet."}
            </li>
          )}
          {visible.map((item) => {
            const tag = rowTag(item);
            return (
              <li key={item.id}>
                <button
                  type="button"
                  className="inbox-row"
                  data-row=""
                  aria-current={item.id === selected?.id ? "true" : undefined}
                  onClick={() => setSelectedId(item.id)}
                >
                  <span className="row-top">
                    <span className="row-from">{senderName(item)}</span>
                    <span className="row-date">{formatDate(item.occurred_on)}</span>
                  </span>
                  <span className="row-title">{item.title}</span>
                  <span className={tag.danger ? "tag tag-danger" : tag.suggested ? "tag tag-suggested" : "tag"}>{tag.text}</span>
                </button>
              </li>
            );
          })}
        </ul>
        <section className="reader" aria-label="Open item">
          {selected ? (
            <article key={selected.id} className="reader-body">
              <button type="button" className="btn btn-quiet reader-back" onClick={() => setSelectedId(null)}>‹ All items</button>
              <h2 className="reader-title">{selected.title}</h2>
              {selected.suspicious_reason && (
                <div className="phishing-banner" role="alert">
                  <strong>Looks like phishing.</strong> {selected.suspicious_reason} Don't follow its links or sign in through it.
                </div>
              )}
              <EmailMeta item={selected} />
              <References references={selected.references} />
              <p className="prewrap reader-text">{selected.body || "No details were added."}</p>
              {selected.tab === "choose_project" || (selected.project_id && selected.project_id !== project.id) ? (
                // Waiting for a project, or a Not relevant email from another project: its project comes first.
                <>
                  <ProjectMove item={selected} onMoved={afterDecision} ask />
                  {selected.tab === "choose_project" && <NoProject item={selected} onDone={afterDecision} commands={commands} />}
                </>
              ) : (
                <>
                  <ResponseActions item={selected} />
                  {selected.mine !== false && <ProjectMove item={selected} onMoved={afterDecision} />}
                  <ItemPlacement
                    item={selected}
                    events={events.data ?? []}
                    payments={payments.data?.payments ?? []}
                    variations={variations.data?.variations ?? []}
                    presetEventId={selected.id === linkedId ? params.get("event") : null}
                    onDone={afterDecision}
                    commands={commands}
                  />
                </>
              )}
            </article>
          ) : (
            <p className="reader-empty quiet">{visible.length ? "Select an item to read it and file it." : ""}</p>
          )}
        </section>
      </div>
      <p className="shortcuts quiet small" aria-hidden="true">
        <kbd>J</kbd> <kbd>K</kbd> move · <kbd>Enter</kbd> file · <kbd>N</kbd> not relevant
      </p>
    </>
  );
}
