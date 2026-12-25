import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, API_BASE, ApiError, sendJson } from "../lib/api";
import { useWelcome } from "../pages/landing/Welcome";

export interface CurrentUser {
  id: string;
  username: string;
  email: string;
  display_name: string;
  role: "admin" | "member";
  company_name: string;
  is_staff?: boolean;
  microsoft_connected?: boolean;
}

/** What the sign-in page offers. Microsoft only appears when it's set up on the server. */
export function useSignInOptions() {
  return useQuery({ queryKey: ["sign-in-options"], queryFn: () => api<{ microsoft: boolean }>("/api/auth/options/"), retry: false });
}

/** The browser goes to the API, which sends it on to Microsoft. purpose "connect" links the signed-in account. */
export const microsoftLink = (purpose: "signin" | "connect") => `${API_BASE}/api/auth/microsoft/login/?purpose=${purpose}`;

export const useFinishMicrosoft = () =>
  useStartSession<{ username: string; company_name: string }>("/api/auth/microsoft/pending/");

async function fetchSession(): Promise<CurrentUser | null> {
  try {
    return await api<CurrentUser>("/api/auth/me/");
  } catch (error) {
    // Signed out is a normal state. Anything else is a real failure.
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function useSession() {
  return useQuery({ queryKey: ["session"], queryFn: fetchSession, retry: false });
}

/** Signing in or up replaces the session and drops any data cached for someone else. */
function useStartSession<TInput>(path: string) {
  const queryClient = useQueryClient();
  const welcome = useWelcome();
  return useMutation({
    mutationFn: (input: TInput) => sendJson<CurrentUser>(path, "POST", input),
    onSuccess: (user) => {
      welcome();
      // Update the session in place: the landing page is watching it, and opens the app when it changes.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "session" });
      queryClient.setQueryData(["session"], user);
    },
  });
}

export const useSignIn = () => useStartSession<{ username: string; password: string }>("/api/auth/login/");
export const useSignUp = () =>
  useStartSession<{ username: string; password: string; company_name: string }>("/api/auth/signup/");

export function useSignOut() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/api/auth/logout/", { method: "POST" }),
    onSuccess: () => {
      queryClient.setQueryData(["session"], null);
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "session" });
    },
  });
}
