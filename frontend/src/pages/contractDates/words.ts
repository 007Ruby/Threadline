import type { ContractDateValues } from "../../api/types";

// What a period can be counted from. Matches backend/tracking/rules.py STARTS.
export const STARTS: Record<string, string> = {
  aware: "becoming aware",
  notice_sent: "sending the notice",
  previous_claim: "the previous interim claim",
  effects_ended: "the effects ending",
  claim_received: "the Engineer receiving the claim",
  rfi_sent: "sending the RFI",
  month_end: "the end of each month",
  statement_sent: "sending the statement",
  statement_received: "the Engineer receiving the statement",
  ipc_certified: "the IPC being certified",
  ipc_received: "receiving the IPC",
  invoice_sent: "sending the tax invoice",
  instructed: "being told to make the change",
  price_sent: "sending your price",
  claim_rejected: "the Engineer rejecting the claim",
  dispute_raised: "raising the dispute",
  dispute_decided: "the decision on the dispute",
  dispute_objected: "objecting to that decision",
};

/** The period in words: "28 days from becoming aware", "No fixed period" or "Not found in the contract". */
export function periodWords(values: Pick<ContractDateValues, "state" | "period_days" | "day_basis" | "counted_from_label">): string {
  if (values.state === "no_fixed_period") return "No fixed period";
  if (values.state === "not_found") return "Not found in the contract";
  if (values.state === "period" && values.period_days) {
    return `${values.period_days} ${values.day_basis === "working" ? "working days" : "days"} from ${values.counted_from_label}`;
  }
  return "Not filled in yet";
}
