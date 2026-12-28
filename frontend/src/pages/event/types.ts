import type { EventType } from "../../api/types";

/** What can cause an event, in the order they're offered. Pick the cause, not what it led to. */
export const EVENT_TYPES: { id: EventType; label: string; help: string }[] = [
  { id: "variation", label: "Variation", help: "The work is changing, or you've been told to do something you think is a change." },
  { id: "access_delay", label: "Access delay", help: "You can't get to the site, or part of it, when you should be able to." },
  { id: "information_delay", label: "Information delay", help: "You're waiting for a drawing or an answer, or the drawings and specification don't match." },
  { id: "site_conditions", label: "Site conditions", help: "You're on site, and what you found isn't what was expected." },
  { id: "other", label: "Other", help: "Anything else. You give it a name." },
];

/** "Information delay", or what the person called it when it's Other. */
export const typeLabel = (type: EventType | "" | undefined, name = "") => name || EVENT_TYPES.find((entry) => entry.id === type)?.label || "";
