import { useMutation } from "@tanstack/react-query";
import { projectPath } from "../../api/queries";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { useToast } from "../../app/Toast";
import { downloadFile } from "../../lib/api";

/** Download the event's claim pack: a Word claim with its appendices, in one zip. */
export function ClaimPackButton({ eventId }: { eventId: string }) {
  const project = useProject();
  const toast = useToast();
  const exportPack = useMutation({
    mutationFn: () => downloadFile(projectPath(project.id, `events/${eventId}/claim-pack/`), "Claim pack.zip"),
    onSuccess: (name) => toast({ message: `Downloaded ${name}. Review the draft before sending it.` }),
    onError: () => toast({ message: "The claim pack couldn't be made. Try again in a moment." }),
  });
  return (
    <LoadingButton type="button" className="btn" pending={exportPack.isPending} onClick={() => exportPack.mutate()}>
      Export claim pack
    </LoadingButton>
  );
}
