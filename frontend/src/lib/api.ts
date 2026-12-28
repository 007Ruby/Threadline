import { putToPerson, type Question } from "./confirm";

// Where the API lives: empty locally (Vite forwards /api), the API's own address when hosted.
export const API_BASE = import.meta.env.VITE_API_URL ?? "";

export class ApiError extends Error {
  // data is the error's whole JSON body, for errors that carry more than a message (such as publish warnings).
  constructor(public readonly status: number, message?: string, public readonly data?: Record<string, unknown>) {
    super(message ?? `The server responded with ${status}.`);
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match?.[1] ?? "";
}

// DRF errors look like {"field": ["message"]}, so show the first message, and keep the body.
async function readError(response: Response): Promise<ApiError> {
  try {
    const data = (await response.json()) as Record<string, unknown>;
    const first = Object.values(data)[0];
    return new ApiError(response.status, Array.isArray(first) ? String(first[0]) : typeof first === "string" ? first : undefined, data);
  } catch {
    return new ApiError(response.status);
  }
}

async function request(path: string, init: RequestInit): Promise<Response> {
  const method = init.method ?? "GET";
  const headers = new Headers(init.headers);
  if (method !== "GET") {
    // A signed-out browser has no CSRF cookie yet, so fetch one first.
    if (!csrfToken()) await fetch(`${API_BASE}/api/auth/csrf/`, { credentials: "include" });
    headers.set("X-CSRFToken", csrfToken());
  }
  const agreed: string[] = [];
  for (;;) {
    const response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" });
    if (response.ok) return response;
    const error = await readError(response);
    const questions = response.status === 409 ? (error.data?.confirm as Question[] | undefined) : undefined;
    if (!questions) throw error;
    // The server noticed something odd and saved nothing. Carrying on sends the same request, naming what was agreed to.
    const reason = await putToPerson(questions);
    if (reason === null) throw new ApiError(409, "Nothing was saved.");
    agreed.push(...questions.map((question) => question.key));
    headers.set("X-Confirmed", agreed.join(","));
    if (reason) headers.set("X-Reason", encodeURIComponent(reason));
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init);
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export function sendJson<T>(path: string, method: "POST" | "PATCH" | "DELETE", body?: unknown): Promise<T> {
  return api<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

/**
 * Fetch a file and save it under the name the server gives. Returns that name.
 * A plain link can't do this on the hosted site: the API is on another address, where links don't carry the
 * API base and the browser ignores a link's download name.
 */
export async function downloadFile(path: string, fallbackName: string, method: "GET" | "POST" = "POST"): Promise<string> {
  const response = await request(path, { method });
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // Give the browser a moment to start the download before freeing the file.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}
