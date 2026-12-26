import { useEffect, useMemo, useState, type MutableRefObject } from "react";
import { Link } from "react-router-dom";
import { projectPath, useProjectMutation } from "../../api/queries";
import type { DuplicateMatch, EventRef, EventSummary, Item, PaymentRow, Suggestion, VariationRow } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { LoadingButton } from "../../app/LoadingButton";
import { HoldButton } from "../../app/HoldButton";
import { sendJson } from "../../lib/api";
import { homeLink } from "../sources/links";

// With more events than this, a search box helps find the right ones.
const SEARCH_FROM = 8;

/** Keyboard shortcuts call into the open item through these. Each is set only while it can run. */
export interface PlacementCommands {
  file?: (() => void) | undefined;
  notRelevant?: (() => void) | undefined;
}

export function filedEvents(item: Item): EventRef[] {
  if (item.events) return item.events;
  return item.event_id ? [{ id: item.event_id, title: item.event_title ?? "" }] : [];
}

export function suggestedEvents(suggestion: Suggestion | null): EventRef[] {
  if (suggestion?.type !== "existing_event") return [];
  if (suggestion.events?.length) return suggestion.events;
  return suggestion.event_id ? [{ id: suggestion.event_id, title: suggestion.event_title ?? "" }] : [];
}

const names = (events: EventRef[]) =>
  events.length <= 2 ? events.map((event) => event.title).join(" and ") : `${events[0]!.title} and ${events.length - 1} more`;

function useItemActions(projectId: string) {
  const path = (itemId: string, action: string) => projectPath(projectId, `items/${itemId}/${action}/`);
  return {
    file: useProjectMutation(projectId, ({ itemId, eventIds, keepPrivate }: { itemId: string; eventIds: string[]; keepPrivate: boolean }) =>
      sendJson(path(itemId, "link"), "POST", { event_ids: eventIds, private: keepPrivate }),
    ),
    unlink: useProjectMutation(projectId, ({ itemId, eventId }: { itemId: string; eventId?: string }) =>
      sendJson(path(itemId, "unlink"), "POST", eventId ? { event_id: eventId } : {}),
    ),
    notRelevant: useProjectMutation(projectId, (itemId: string) => sendJson(path(itemId, "not-relevant"), "POST")),
    relevant: useProjectMutation(projectId, (itemId: string) => sendJson(path(itemId, "relevant"), "POST")),
    bin: useProjectMutation(projectId, (itemId: string) => sendJson(projectPath(projectId, `items/${itemId}/`), "DELETE")),
    restore: useProjectMutation(projectId, (itemId: string) => sendJson(path(itemId, "restore"), "POST")),
    duplicate: useProjectMutation(projectId, ({ itemId, of }: { itemId: string; of: string }) => sendJson(path(itemId, "duplicate"), "POST", { of })),
  };
}

/** A copy of something the person can already see. They decide: set it aside, or file it anyway. */
function DuplicateNote({ match, onNotNeeded, onFileAnyway }: { match: DuplicateMatch; onNotNeeded: () => void; onFileAnyway: () => void }) {
  const where = match.events.length ? ` under ${names(match.events)}` : "";
  const who = match.owner === "you" ? "You" : match.owner;
  return (
    <div className="duplicate-note" role="note">
      <p>
        {match.how === "exact" ? (
          <>{who} already filed this email{where}.</>
        ) : (
          <>This looks like a forwarded copy of “{match.title}”, which {match.owner === "you" ? "you" : match.owner} filed{where}.</>
        )}
      </p>
      <div className="row">
        <button type="button" className="btn btn-primary" onClick={onNotNeeded}>Not needed</button>
        <button type="button" className="btn" onClick={onFileAnyway}>File anyway</button>
      </div>
    </div>
  );
}

function SuggestionNote({ suggestion }: { suggestion: Suggestion }) {
  const events = suggestedEvents(suggestion);
  return (
    <div className="suggestion">
      {suggestion.type === "existing_event" ? (
        <p>
          Suggested: {events.map((event, index) => (
            <span key={event.id}>{index > 0 && " + "}<strong>{event.title}</strong></span>
          ))}. {events.length > 1 ? "They're" : "It's"} ticked below.
        </p>
      ) : (
        <p>Nothing you have fits. Suggested new {suggestion.is_variation ? "variation" : "event"}: <strong>{suggestion.title}</strong>.</p>
      )}
      <p className="quiet small">{suggestion.reason}</p>
    </div>
  );
}

/** Where an item belongs. The AI's events are ticked, but nothing changes until the person files it. */
export function ItemPlacement(props: {
  item: Item;
  events: EventSummary[];
  payments?: PaymentRow[];
  variations?: VariationRow[];
  presetEventId: string | null;
  onDone: () => void;
  commands?: MutableRefObject<PlacementCommands>;
}) {
  const { item, events, payments = [], variations = [], presetEventId, onDone, commands } = props;
  const project = useProject();
  const actions = useItemActions(project.id);
  const toast = useToast();
  const filed = filedEvents(item);
  const suggested = suggestedEvents(item.suggestion);
  const unfiled = filed.length === 0;
  const justCreated = presetEventId !== null && !filed.some((event) => event.id === presetEventId);
  const [ticked, setTicked] = useState<string[]>(() => {
    if (presetEventId) return [...new Set([presetEventId, ...filed.map((event) => event.id)])];
    return (unfiled ? suggested : filed).map((event) => event.id);
  });
  // Filing shares with the project unless this is ticked. Already-filed items start with their current setting.
  const [keepPrivate, setKeepPrivate] = useState(Boolean(item.private));
  const [query, setQuery] = useState("");
  const [fileAnyway, setFileAnyway] = useState(false);
  const duplicate = unfiled && !fileAnyway ? item.duplicate ?? null : null;
  const failure = Object.values(actions).find((action) => action.isError);
  const yours = item.tab === "you";
  const setAside = item.tab === "not_relevant" || (yours && Boolean(item.not_relevant));
  const suggestsNewEvent = unfiled && item.suggestion?.type === "new_event" && !justCreated;

  // Open events, plus any closed one the item is already filed under.
  const choices = useMemo(
    () => events.filter((event) => event.status !== "closed" || filed.some((f) => f.id === event.id)),
    [events, filed],
  );
  // Payments take emails too. Paid ones step aside unless the item is already there.
  const months: EventRef[] = payments
    .filter((payment) => payment.file_id && (payment.stage !== "paid" || filed.some((f) => f.id === payment.file_id)))
    .map((payment) => ({ id: payment.file_id!, title: `${payment.month_label} payment` }));
  // The same for variations, once closed. Named as the letters call them, so "EI-044" finds one.
  const changes: EventRef[] = variations
    .filter((variation) => !variation.closed_on || filed.some((f) => f.id === variation.file_id))
    .map((variation) => ({ id: variation.file_id, title: variation.reference ? `${variation.reference}: ${variation.title}` : variation.title, variation_id: variation.id }));
  const everything = [...choices, ...changes, ...months];
  const matches = (event: EventRef) => event.title.toLowerCase().includes(query.trim().toLowerCase());
  const shown = choices.filter(matches);
  const unchanged = ticked.length === filed.length && ticked.every((id) => filed.some((event) => event.id === id));
  const canFile = ticked.length > 0 && (!unchanged || keepPrivate !== Boolean(item.private)) && !actions.file.isPending;
  const filing = actions.file.isPending;
  const previous = filed.map((event) => event.id);

  // Put things back as they were before this change.
  const restore = () =>
    previous.length > 0
      ? actions.file.mutate({ itemId: item.id, eventIds: previous, keepPrivate: Boolean(item.private) })
      : actions.unlink.mutate({ itemId: item.id });

  const file = () => {
    const chosen = everything.filter((event) => ticked.includes(event.id));
    actions.file.mutateAsync({ itemId: item.id, eventIds: ticked, keepPrivate }).then(() => {
      toast({ message: `Filed under ${names(chosen)}${keepPrivate ? ", kept private" : ""}.`, onAction: restore });
      onDone();
    }, () => undefined);
  };
  const setItemAside = () => {
    actions.notRelevant.mutateAsync(item.id).then(() => {
      toast({
        message: `Marked “${item.title}” not relevant.`,
        onAction: () => (previous.length > 0 ? restore() : actions.relevant.mutate(item.id)),
      });
      onDone();
    }, () => undefined);
  };

  // Only unfiled items go to the Bin. They're private to their owner, so the owner moves them.
  const binButton = unfiled && (
    <HoldButton
      label="move this item to the Bin"
      onConfirm={() =>
        actions.bin.mutateAsync(item.id).then(() => {
          toast({ message: `Moved “${item.title}” to the Bin.`, onAction: () => actions.restore.mutate(item.id) });
          onDone();
        }, () => undefined)
      }
    >
      Move to Bin
    </HoldButton>
  );

  useEffect(() => {
    if (!commands) return;
    commands.current = setAside ? {} : { file: canFile ? file : undefined, notRelevant: setItemAside };
    return () => {
      commands.current = {};
    };
  });

  const notNeeded = (match: DuplicateMatch) =>
    actions.duplicate.mutateAsync({ itemId: item.id, of: match.item_id }).then(() => {
      toast({ message: `Set aside as a copy of “${match.title}”.`, onAction: () => actions.relevant.mutate(item.id) });
      onDone();
    }, () => undefined);

  if (setAside) {
    return (
      <div className="placement">
        {item.duplicate_of && <p className="small quiet">Not needed: a copy of “{item.duplicate_of.title}”.</p>}
        {item.suggestion?.type === "not_relevant" && (
          <div className="suggestion"><p>Filed here by the AI.</p><p className="quiet small">{item.suggestion.reason}</p></div>
        )}
        {failure && <Failed error={failure.error} />}
        <div className="row">
          <button type="button" className="btn" onClick={() => actions.relevant.mutate(item.id)}>
            {yours ? "Mark relevant" : "Move back to Action required"}
          </button>
          {binButton}
        </div>
      </div>
    );
  }

  return (
    <div className="placement">
      {justCreated && <p className="notice-ok" role="status">Created and ticked below. Select File to save.</p>}
      {duplicate && (
        <DuplicateNote
          match={duplicate}
          onNotNeeded={() => notNeeded(duplicate)}
          onFileAnyway={() => {
            setFileAnyway(true);
            if (duplicate.events.length) setTicked(duplicate.events.map((event) => event.id));
          }}
        />
      )}
      {!justCreated && unfiled && item.suggestion && <SuggestionNote suggestion={item.suggestion} />}
      {failure && <Failed error={failure.error} />}
      {!unfiled && (
        <div className="filed-under">
          <span className="quiet small">Filed under</span>
          {filed.map((event) => (
            <span key={event.id} className="chip">
              <Link to={homeLink(event)}>{event.title}</Link>
              <button
                type="button"
                aria-label={`Remove from ${event.title}`}
                onClick={() =>
                  actions.unlink.mutateAsync({ itemId: item.id, eventId: event.id }).then(() => {
                    setTicked((ids) => ids.filter((id) => id !== event.id));
                    toast({ message: `Removed from ${event.title}.`, onAction: restore });
                  }, () => undefined)
                }
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      {everything.length > SEARCH_FROM && (
        <input className="event-search" type="search" placeholder="Find an event, variation or payment" aria-label="Find an event, variation or payment" value={query} onChange={(event) => setQuery(event.target.value)} />
      )}
      {[{ legend: "File under an event", options: shown }, { legend: "File under a variation", options: changes.filter(matches) }, { legend: "File under a payment", options: months.filter(matches) }].map(({ legend, options }) => (options.length > 0 || legend.endsWith("event")) && (
      <fieldset key={legend} className="event-picker">
        <legend>{legend}</legend>
        {choices.length === 0 && legend.endsWith("event") && <p className="quiet small">No events yet. Create one for this item.</p>}
        <div className="event-options">
          {options.map((event) => (
            <label key={event.id} className="event-option">
              <input
                type="checkbox"
                checked={ticked.includes(event.id)}
                onChange={(change) =>
                  setTicked((ids) => (change.target.checked ? [...ids, event.id] : ids.filter((id) => id !== event.id)))
                }
              />
              <span>{event.title}</span>
              {suggested.some((s) => s.id === event.id) && unfiled && <span className="tag tag-suggested">Suggested</span>}
            </label>
          ))}
        </div>
      </fieldset>
      ))}
      <label className="keep-private">
        <input type="checkbox" checked={keepPrivate} onChange={(change) => setKeepPrivate(change.target.checked)} />
        <span>
          Keep private
          <span className="quiet small"> Only you will see it there. Colleagues see no sign of it.</span>
        </span>
      </label>
      <div className="row">
        <LoadingButton type="button" className="btn btn-primary" pending={filing} disabled={!canFile && !filing} onClick={file}>
          {ticked.length > 1 ? `File in ${ticked.length} places` : "File"}
        </LoadingButton>
        <Link className={suggestsNewEvent ? "btn btn-primary" : "btn"} to={`/events/new?item=${item.id}`}>
          {suggestsNewEvent ? `Review suggested ${item.suggestion!.is_variation ? "variation" : "event"}` : "New event or variation"}
        </Link>
        <button type="button" className="btn btn-quiet" onClick={setItemAside}>Mark not relevant</button>
        {binButton && <span className="push-right">{binButton}</span>}
      </div>
    </div>
  );
}
