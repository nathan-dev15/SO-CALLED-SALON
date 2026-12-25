import {vi} from 'vitest';

/** `headers` is for the few answers whose headers carry meaning, such as `Retry-After` on a 429. */
type Reply = {body: unknown; status?: number; headers?: Record<string, string>};

/**
 * Fakes the backend for server code. Each key is an endpoint variable (for example `SESSION_ENDPOINT`);
 * calls to any other endpoint get a 404. Returns the fetch mock so tests can assert on calls.
 */
export function stubBackend(replies: Record<string, Reply>) {
  vi.stubEnv('API_BASE_URL', 'http://backend.test');
  for (const endpoint of Object.keys(replies)) vi.stubEnv(endpoint, `/${endpoint}`);
  const fetchMock = vi.fn(async (input: string | URL | Request) => {
    const url = new URL(input instanceof Request ? input.url : input);
    const reply = replies[url.pathname.slice(1)];
    return reply
      ? Response.json(reply.body, {status: reply.status ?? 200, headers: reply.headers})
      : new Response(null, {status: 404});
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}
