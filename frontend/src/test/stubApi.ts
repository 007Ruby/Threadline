import { vi } from "vitest";

type Route = unknown | ((body: never) => unknown);

/** Fake the API. Keys look like "GET /api/projects/". Function routes receive the sent body. */
export function stubApi(routes: Record<string, Route>) {
  const sent: { route: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const route = `${init?.method ?? "GET"} ${path}`;
      // Uploads send a form, which is recorded as it is; everything else is JSON.
      const body: unknown = init?.body instanceof FormData ? init.body : init?.body ? JSON.parse(String(init.body)) : undefined;
      sent.push({ route, body });
      if (!(route in routes)) return new Response(null, { status: 404 });
      const handler = routes[route];
      const result = typeof handler === "function" ? (handler as (input: unknown) => unknown)(body) : handler;
      return new Response(result === undefined ? null : JSON.stringify(result), { status: result === undefined ? 204 : 200 });
    }),
  );
  return { sent: (route: string) => sent.filter((call) => call.route === route).map((call) => call.body) };
}
