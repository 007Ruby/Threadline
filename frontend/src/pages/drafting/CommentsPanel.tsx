import { useRef, useState } from "react";
import type { Draft } from "../../api/types";
import { Failed } from "../../app/Status";
import { LoadingButton } from "../../app/LoadingButton";

interface Props {
  draft: Draft;
  locked: boolean;  // The AI is writing: everything here is greyed out until it's done.
  addComment: { mutate: (text: string, options?: { onSuccess?: () => void }) => void; isPending: boolean; error: unknown };
  upload: { mutate: (input: { file: File; keepPrivate: boolean }, options?: { onSuccess?: () => void }) => void; isPending: boolean; error: unknown };
  remove: { mutate: (commentId: string) => void; error: unknown };
}

/** Comments and uploads the next redraft will use. Typed facts are marked unsourced, because they come from you. */
export function CommentsPanel({ draft, locked, addComment, upload, remove }: Props) {
  const [text, setText] = useState("");
  const [keepPrivate, setKeepPrivate] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  // Uploads on an event become records; on an unfiled or private email they stay with that email.
  const becomesRecord = Boolean(draft.event) || Boolean(draft.item && draft.item.events.length > 0 && !draft.item.private);
  return (
    <section className={locked ? "panel is-locked" : "panel"} aria-label="Comments or additions" aria-disabled={locked}>
      <h2>Comments or additions</h2>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          addComment.mutate(text.trim(), { onSuccess: () => setText("") });
        }}
      >
        <label className="field">
          What should change or be added?
          <textarea rows={3} value={text} maxLength={5000} disabled={locked} onChange={(event) => setText(event.target.value)} />
        </label>
        <div><LoadingButton type="submit" className="btn" pending={addComment.isPending} disabled={locked || !text.trim()}>Add comment</LoadingButton></div>
      </form>
      <div className="row">
        <input
          ref={fileInput}
          type="file"
          className="sr-only"
          aria-label="Upload a file"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) upload.mutate({ file, keepPrivate }, { onSuccess: () => setKeepPrivate(false) });
            event.target.value = "";
          }}
        />
        <LoadingButton type="button" className="btn" pending={upload.isPending} disabled={locked} onClick={() => fileInput.current?.click()}>Upload a file</LoadingButton>
        {becomesRecord && (
          <label className="row small">
            <input type="checkbox" checked={keepPrivate} disabled={locked} onChange={(event) => setKeepPrivate(event.target.checked)} />
            Keep private
          </label>
        )}
      </div>
      <p className="quiet small">
        {becomesRecord
          ? "Uploads are saved as records on the event, shared with the project. A file kept private is saved for you only and can't be cited."
          : "Uploads stay with this email, visible only to you."}
      </p>
      {[addComment.error, upload.error, remove.error].filter(Boolean).map((error, index) => <Failed key={index} error={error} />)}
      {draft.comments.length > 0 && (
        <ul className="member-list" aria-label="Your comments">
          {draft.comments.map((comment) => (
            <li key={comment.id} className="row">
              <span className="doc-name prewrap">{comment.upload_name ? `Uploaded: ${comment.upload_name}` : comment.text}</span>
              {comment.used ? (
                <span className="quiet small">Used in the draft</span>
              ) : (
                <button type="button" className="btn btn-quiet" disabled={locked} aria-label={`Remove: ${comment.upload_name || comment.text}`} onClick={() => remove.mutate(comment.id)}>
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
