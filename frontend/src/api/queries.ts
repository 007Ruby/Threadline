import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { AiProblems,
  ContractChanges,
  BinContents,
  Brief,
  CalendarMonth,
  ChatThreadDetail,
  ChatThreadSummary,
  ContractPartText,
  CompanyDomains,
  DeletedProject,
  ContractDates,
  ContractSummary,
  Draft,
  DraftSummary,
  HistoryEntry,
  DueDateSource,
  EventDetail,
  EventNext,
  EventSummary,
  Forwarding,
  Item,
  Member,
  MyReport,
  Note,
  PaymentDetail,
  Payments,
  Publication,
  Project,
  StaffReport,
  StaffReportDetail,
  Today,
} from "./types";

export const projectPath = (projectId: string, suffix = "") => `/api/projects/${projectId}/${suffix}`;

// Every record query starts with this key, so one change can refresh them all.
const scope = (projectId: string) => ["project", projectId];

function useProjectQuery<T>(projectId: string, suffix: string, enabled = true) {
  return useQuery({ queryKey: [...scope(projectId), suffix], queryFn: () => api<T>(projectPath(projectId, suffix)), enabled });
}

export const useProjects = () => useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/api/projects/") });
// Starts with "projects", so deleting or restoring one refreshes both lists.
export const useDeletedProjects = () => useQuery({ queryKey: ["projects", "deleted"], queryFn: () => api<DeletedProject[]>("/api/projects/deleted/") });
export const useMembers = (projectId: string) => useProjectQuery<Member[]>(projectId, "members/");
export const useEvents = (projectId: string, enabled = true) => useProjectQuery<EventSummary[]>(projectId, "events/", enabled);
export const useEvent = (projectId: string, eventId: string) => useProjectQuery<EventDetail>(projectId, `events/${eventId}/`);
export const useItems = (projectId: string) => useProjectQuery<Item[]>(projectId, "items/");
export const useBin = (projectId: string) => useProjectQuery<BinContents>(projectId, "bin/");
export function useItem(projectId: string, itemId: string | null) {
  return useQuery({
    queryKey: [...scope(projectId), `items/${itemId}/`],
    queryFn: () => api<Item>(projectPath(projectId, `items/${itemId}/`)),
    enabled: itemId !== null,
  });
}
export const useBrief = (projectId: string, enabled = true) => useProjectQuery<Brief>(projectId, "brief/", enabled);
export const useCalendar = (projectId: string, month: string) => useProjectQuery<CalendarMonth>(projectId, `calendar/?month=${month}`);
export const useContract = (projectId: string) => useProjectQuery<ContractSummary>(projectId, "contract/");
export const useContractChanges = (projectId: string) => useProjectQuery<ContractChanges>(projectId, "contract/changes/");
export const useContractText = (projectId: string) => useProjectQuery<{ parts: ContractPartText[] }>(projectId, "contract/text/");
export const useChatThreads = (projectId: string) => useProjectQuery<ChatThreadSummary[]>(projectId, "chats/");
export function useChatThread(projectId: string, threadId: string | null) {
  return useQuery({
    queryKey: [...scope(projectId), `chats/${threadId}/`],
    queryFn: () => api<ChatThreadDetail>(projectPath(projectId, `chats/${threadId}/`)),
    enabled: threadId !== null,
  });
}
export function useDeadlineSource(projectId: string, deadlineId: string, enabled: boolean) {
  return useQuery({
    queryKey: [...scope(projectId), `deadlines/${deadlineId}/source/`],
    queryFn: () => api<DueDateSource>(projectPath(projectId, `deadlines/${deadlineId}/source/`)),
    enabled,
  });
}
export const useMyReports = (projectId: string) => useProjectQuery<MyReport[]>(projectId, "reports/");
export const useStaffReports = (status: string) =>
  useQuery({ queryKey: ["review", status], queryFn: () => api<StaffReport[]>(`/api/review/reports/${status ? `?status=${status}` : ""}`) });
export function useStaffReport(reportId: string | null) {
  return useQuery({
    queryKey: ["review", "report", reportId],
    queryFn: () => api<StaffReportDetail>(`/api/review/reports/${reportId}/`),
    enabled: reportId !== null,
  });
}
export const useForwarding = (projectId: string) => useProjectQuery<Forwarding>(projectId, "forwarding/");
export const useAiProblems = (projectId: string) => useProjectQuery<AiProblems>(projectId, "ai-problems/");
export const useNotes = (projectId: string) => useProjectQuery<Note[]>(projectId, "notes/");
const READING_POLL_MS = 2000;
/** The contract's dates. Checks back while Threadline is still reading the contract. */
export function useContractDates(projectId: string) {
  return useQuery({
    queryKey: [...scope(projectId), "contract-dates/"],
    queryFn: () => api<ContractDates>(projectPath(projectId, "contract-dates/")),
    refetchInterval: (query) => (query.state.data?.reading?.state === "reading" ? READING_POLL_MS : false),
  });
}
export const useCompanyDomains = () =>
  useQuery({ queryKey: ["company-domains"], queryFn: () => api<CompanyDomains>("/api/auth/company/domains/") });

export const useToday = (projectId: string) => useProjectQuery<Today>(projectId, "today/");
export const useEventNext = (projectId: string, eventId: string) => useProjectQuery<EventNext>(projectId, `events/${eventId}/next/`);

export const usePayments = (projectId: string) => useProjectQuery<Payments>(projectId, "payments/");
export function usePayment(projectId: string, paymentId: string | null) {
  return useQuery({
    queryKey: [...scope(projectId), `payments/${paymentId}/`],
    queryFn: () => api<PaymentDetail>(projectPath(projectId, `payments/${paymentId}/`)),
    enabled: paymentId !== null,
  });
}


// home is where they belong: "events/<id>" or "payments/<id>".
export const useDrafts = (projectId: string, home: string) => useProjectQuery<DraftSummary[]>(projectId, `${home}/drafts/`);

export const useItemResponses = (projectId: string, itemId: string, enabled: boolean) =>
  useProjectQuery<DraftSummary[]>(projectId, `items/${itemId}/responses/`, enabled);

export const useDraftHistory = (projectId: string, draftId: string) => useProjectQuery<HistoryEntry[]>(projectId, `drafts/${draftId}/history/`);
export const usePublished = (projectId: string, home: string) => useProjectQuery<Publication[]>(projectId, `${home}/published/`);
export const usePublication = (projectId: string, publicationId: string) => useProjectQuery<Publication>(projectId, `published/${publicationId}/`);

const DRAFT_POLL_MS = 1500;

/** A draft, or an earlier version of it. Checks back while the AI is still writing. */
export function useDraft(projectId: string, draftId: string, version: number | null) {
  return useQuery({
    queryKey: [...scope(projectId), `drafts/${draftId}/`, version],
    queryFn: () => api<Draft>(projectPath(projectId, `drafts/${draftId}/${version ? `?version=${version}` : ""}`)),
    refetchInterval: (query) => (query.state.data?.status === "writing" ? DRAFT_POLL_MS : false),
  });
}

/** Runs a change, then refreshes every page's data for the project. */
export function useProjectMutation<TInput, TResult = unknown>(projectId: string, change: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: scope(projectId) });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}
