import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { projectPath, useItem, useProjectMutation } from "../api/queries";
import type { Began, EventType, Item } from "../api/types";
import { LoadingButton } from "../app/LoadingButton";
import { useProject } from "../app/ProjectContext";
import { Failed, Loading } from "../app/Status";
import { toIso } from "../data/dates";
import { sendJson } from "../lib/api";
import { EVENT_TYPES } from "./event/types";

// How letters number a change: EI-044, SI 12, VO-3.
const NUMBERED = /\b(?:EI|SI|VO|VOR)\s*-?\s*\d+\b/i;

// awareOn is the earlier of when it happened and when the email came: the safe guess for a day a notice counts from.
function prefill(item: Item | null) {
  const suggestion = item?.suggestion?.type === "new_event" ? item.suggestion : null;
  return {
    title: suggestion?.title || (item?.title ?? ""), description: suggestion?.description ?? "", type: suggestion?.cause ?? ("" as const), name: suggestion?.cause_name ?? "",
    quote: suggestion?.cause_quote ?? "", inWriting: suggestion?.in_writing ?? true, began: suggestion?.began ?? ("instructed" as const), reference: item?.title.match(NUMBERED)?.[0] ?? "",
    occurredOn: suggestion?.occurred_on ?? item?.occurred_on ?? "", awareOn: [suggestion?.occurred_on, item?.occurred_on].filter(Boolean).sort()[0] ?? toIso(new Date()), suggestionId: suggestion?.id ?? null,
  };
}

const BEGAN: { id: Began; label: string }[] = [
  { id: "instructed", label: "They told you to make a change" }, { id: "noticed", label: "You think it's a change, and nobody has said so" }, { id: "requested", label: "They asked you for a proposal" },
];

/** What the first step will be, so choosing a type never feels like a leap. */
function firstStep(type: EventType, inWriting: boolean, began: Began) {
  if (type === "variation" && began === "noticed") return "tell the Engineer you think it's a change, with a notice.";
  if (type === "variation" && began === "requested") return "send your proposal. Starting before a variation order arrives may risk time or money.";
  if (type === "variation") return inWriting ? "send your price and time." : "confirm the instruction in writing.";
  return {
    access_delay: "ask the Engineer when you'll get in, saying what's blocked and since when.", information_delay: "ask for it with an RFI.",
    site_conditions: "tell the Engineer what you found, and ask what to do.", other: "nothing yet. Threadline watches for lost time or extra cost.",
  }[type];
}

/** A new event. The AI fills in what the email says, and anything can be changed before saving. */
function NewForm({ item }: { item: Item | null }) {
  const project = useProject();
  const navigate = useNavigate();
  const start = prefill(item);
  const [title, setTitle] = useState(start.title);
  const [type, setType] = useState<EventType | "">(start.type);
  const [name, setName] = useState(start.name);
  const [inWriting, setInWriting] = useState(start.inWriting);
  const [began, setBegan] = useState<Began>(start.began);
  const [reference, setReference] = useState(start.reference);
  const [description, setDescription] = useState(start.description);
  const [awareOn, setAwareOn] = useState(start.awareOn);
  const told = type === "variation";
  const ready = title.trim() && awareOn && type && (type !== "other" || name.trim());
  const create = useProjectMutation(project.id, () =>
    sendJson<{ id: string }>(projectPath(project.id, "events/"), "POST", {
      title: title.trim(), description, type, occurred_on: start.occurredOn || awareOn,
      ...(type === "other" ? { type_name: name.trim() } : {}),
      ...(told ? { reference: reference.trim(), in_writing: began !== "instructed" || inWriting, began, instructed_on: awareOn } : { aware_on: awareOn }),
      ...(start.suggestionId ? { suggestion_id: start.suggestionId } : {}),
    }),
  );
  return (
    <form
      className="panel stack narrow"
      onSubmit={(event) => {
        event.preventDefault();
        // Straight back to the item, with the new event chosen and ready to save.
        create.mutate(undefined, { onSuccess: (created) => navigate(item ? `/?item=${item.id}&event=${created.id}` : `/events/${created.id}`) });
      }}
    >
      <h1>New event</h1>
      {item && (
        <p className="quiet">
          For “{item.title}”. {start.suggestionId ? "The AI filled this in from the email. " : ""}Change anything you like, then save.
        </p>
      )}
      <label className="field">Title<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <fieldset className="event-picker">
        <legend>What caused it?</legend>
        {start.quote && type === start.type && <p className="small">From the email: <q>{start.quote}</q></p>}
        {start.suggestionId && !start.type && !type && <p className="small">The email doesn't make this clear, so pick one.</p>}
        <div className="cause-options">
          {EVENT_TYPES.map((entry) => (
            <label key={entry.id}><input type="radio" name="type" checked={type === entry.id} onChange={() => setType(entry.id)} /><span><strong>{entry.label}</strong><span className="quiet small">{entry.help}</span></span></label>
          ))}
        </div>
      </fieldset>
      <label className="field">
        {!told || began === "noticed" ? "When did you become aware of it?" : began === "requested" ? "When did they ask?" : "When were you told?"}
        <input type="date" value={awareOn} onChange={(event) => setAwareOn(event.target.value)} />
        <span className="quiet small">A notice counts from this day.</span>
      </label>
      {type === "other" && <label className="field">What would you call it?<input value={name} maxLength={60} placeholder="Such as Storm damage" onChange={(event) => setName(event.target.value)} /></label>}
      {told && (
        <>
          <fieldset className="event-picker">
            <legend>How did it begin?</legend>
            <div className="cause-options">
              {BEGAN.map(({ id, label }) => <label key={id}><input type="radio" name="began" checked={began === id} onChange={() => setBegan(id)} /><strong>{label}</strong></label>)}
            </div>
          </fieldset>
          {began === "instructed" && <fieldset className="event-picker">
            <legend>How were you told?</legend>
            <div className="cause-options">
              <label><input type="radio" name="told" checked={inWriting} onChange={() => setInWriting(true)} /><strong>In writing</strong></label>
              <label><input type="radio" name="told" checked={!inWriting} onChange={() => setInWriting(false)} /><strong>Verbally</strong></label>
            </div>
          </fieldset>}
          <label className="field">Its number (optional)<input value={reference} placeholder="Such as EI-044" onChange={(event) => setReference(event.target.value)} /></label>
        </>
      )}
      <label className="field">Description<textarea rows={4} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      {type && <p role="status"><strong>First step:</strong> {firstStep(type, inWriting, began)}{type !== "other" && !(told && began !== "instructed") && " A notice comes up too, so you don't lose the right to claim."}</p>}
      {create.isError && <Failed error={create.error} />}
      <div className="row">
        <LoadingButton type="submit" className="btn btn-primary" pending={create.isPending} disabled={!ready}>Save event</LoadingButton>
        <Link className="btn" to={item ? `/?item=${item.id}` : "/events"}>Cancel</Link>
      </div>
    </form>
  );
}

export function NewEventPage() {
  const project = useProject();
  const [params] = useSearchParams();
  const itemId = params.get("item");
  const item = useItem(project.id, itemId);
  if (itemId && item.isPending) return <Loading />;
  if (itemId && item.isError) return <Failed error={item.error} />;
  return <NewForm key={item.data?.id ?? "blank"} item={item.data ?? null} />;
}
