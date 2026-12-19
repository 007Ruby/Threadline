import type { ChatMessage } from "../../api/types";

/** Warns before an answer that used records only you can see, so private content isn't pasted into shared work. */
export function PrivateSources({ message }: { message: ChatMessage }) {
  const used = [...new Map(message.citations.filter((c) => c.private).map((c) => [c.label, c])).values()];
  if (used.length > 0) {
    return (
      <div className="private-sources" role="note">
        <strong>🔒 This answer uses records only you can see:</strong> {used.map((c) => c.label).join("; ")}.{" "}
        Colleagues can't see them, so check those parts before pasting this anywhere shared.
      </div>
    );
  }
  if (message.private_in_reach) {
    return (
      <div className="private-sources quiet" role="note">
        🔒 Records only you can see were available to this answer. None is cited, but check before sharing it.
      </div>
    );
  }
  return null;
}
