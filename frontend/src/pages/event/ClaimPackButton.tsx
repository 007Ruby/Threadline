import { useMutation } from "@tanstack/react-query";
import { projectPath } from "../../api/queries";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { useToast } from "../../app/Toast";
import { downloadFile } from "../../lib/api";

/** Download the latest published claim as a Word document with its appendices, in one zip. */
export function ClaimPackButton({ eventId, ready }: { eventId: string; ready: boolean }) {
  const project = useProject();
  const toast = useToast();
  const exportPack = useMutation({
    mutationFn: () => downloadFile(projectPath(project.id, `events/${eventId}/claim-pack/`), "Claim pack.zip"),
    onSuccess: (name) => toast({ message: `Downloaded ${name}.` }),
    onError: () => toast({ message: "The claim pack couldn't be made. Try again in a moment." }),
  });
  return (
    <LoadingButton
      type="button" className="btn" pending={exportPack.isPending} disabled={!ready}
      title={ready ? undefined : "Publish a claim to this event first"}
      onClick={() => exportPack.mutate()}
    >
      Export claim pack
    </LoadingButton>
  );
}
