import { projectPath, useProjectMutation } from "../../api/queries";
import type { Item } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { sendJson } from "../../lib/api";

/** Says a person has read an email that seemed written to the AI, so the AI may read it as evidence. */
export function LookedAt({ itemId }: { itemId: string }) {
  const project = useProject();
  const act = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `items/${itemId}/looked-at/`), "POST"));
  return (
    <>
      <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate(undefined)}>I've read it, carry on</button>
      {act.isError && <Failed error={act.error} />}
    </>
  );
}

export function HeldEmail({ item }: { item: Item }) {
  return (
    <div className="phishing-banner" role="alert">
      <p><strong>Read this one yourself first.</strong> It seems to be written to an AI: “{item.held}”. Threadline suggests nothing from it until you say it's fine.</p>
      <LookedAt itemId={item.id} />
    </div>
  );
}
