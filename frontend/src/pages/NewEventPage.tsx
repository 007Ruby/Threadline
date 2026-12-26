import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { projectPath, useItem, useProjectMutation } from "../api/queries";
import type { Item } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { Failed, Loading } from "../app/Status";
import { sendJson } from "../lib/api";
import { LoadingButton } from "../app/LoadingButton";

// How letters number a change: EI-044, SI 12, VO-3.
const NUMBERED = /\b(?:EI|SI|VO|VOR)\s*-?\s*\d+\b/i;

function prefill(item: Item | null) {
  const suggestion = item?.suggestion?.type === "new_event" ? item.suggestion : null;
  const reference = item?.title.match(NUMBERED)?.[0] ?? "";
  if (suggestion) {
    return {
      kind: suggestion.is_variation ? "variation" as const : "event" as const, title: suggestion.title, description: suggestion.description, reference,
      occurredOn: suggestion.occurred_on ?? item!.occurred_on, suggestionId: suggestion.id,
    };
  }
  return { kind: "event" as const, title: item?.title ?? "", description: "", reference, occurredOn: item?.occurred_on ?? "", suggestionId: null };
}

/** A new event or variation. The AI picks which to start on, and the person can change it. */
function NewForm({ item }: { item: Item | null }) {
  const project = useProject();
  const navigate = useNavigate();
  const start = prefill(item);
  const [kind, setKind] = useState<"event" | "variation">(start.kind);
  const [title, setTitle] = useState(start.title);
  const [reference, setReference] = useState(start.reference);
  const [description, setDescription] = useState(start.description);
  const [occurredOn, setOccurredOn] = useState(start.occurredOn);
  const changing = kind === "variation";
  const create = useProjectMutation(project.id, () =>
    sendJson<{ id: string; file_id?: string }>(projectPath(project.id, changing ? "variations/" : "events/"), "POST", {
      title: title.trim(),
      description,
      ...(changing ? { reference: reference.trim(), instructed_on: occurredOn || null } : { occurred_on: occurredOn || null }),
      ...(start.suggestionId ? { suggestion_id: start.suggestionId } : {}),
    }),
  );
  const back = item ? `/?item=${item.id}` : "/events";

  return (
    <form
      className="panel stack narrow"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate(undefined, {
          // Straight back to the item, with the new one chosen and ready to save.
          onSuccess: (created) => navigate(item ? `/?item=${item.id}&event=${created.file_id ?? created.id}` : changing ? `/variations/${created.id}` : `/events/${created.id}`),
        });
      }}
    >
      <h1>{changing ? "New variation" : "New event"}</h1>
      {item && (
        <p className="quiet">
          For “{item.title}”. {start.suggestionId ? "The AI filled this in from the email. " : ""}Change anything you like, then save.
        </p>
      )}
      <fieldset className="event-picker">
        <legend>What is it?</legend>
        <label className="event-option"><input type="radio" name="kind" checked={!changing} onChange={() => setKind("event")} /><span>An event<span className="quiet small"> Something that happened, such as a delay or late drawings.</span></span></label>
        <label className="event-option"><input type="radio" name="kind" checked={changing} onChange={() => setKind("variation")} /><span>A variation<span className="quiet small"> You were told to change the work.</span></span></label>
      </fieldset>
      <label className="field">Title<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      {changing && <label className="field">Its number (optional)<input value={reference} onChange={(event) => setReference(event.target.value)} /></label>}
      <label className="field">Description<textarea rows={4} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      <label className="field">{changing ? "When you were told" : "Date it started"}<input type="date" value={occurredOn} onChange={(event) => setOccurredOn(event.target.value)} /></label>
      {create.isError && <Failed error={create.error} />}
      <div className="row">
        <LoadingButton type="submit" className="btn btn-primary" pending={create.isPending} disabled={!title.trim()}>{changing ? "Save variation" : "Save event"}</LoadingButton>
        <Link className="btn" to={back}>Cancel</Link>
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
