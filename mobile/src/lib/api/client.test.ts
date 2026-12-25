/**
 * The client's two load-bearing behaviours: it does not invent a path prefix, and it maps
 * the backend's one error envelope onto the typed union.
 *
 * The prefix test is the important one. `GET /public/salons` is the only route we call that
 * is not under `/api/v1`, so a client that assumed a version prefix would 404 on the very
 * first customer screen.
 */

import { z } from 'zod';

import { apiRequest, setTokenProvider } from './client';
import type { ApiError } from './errors';

const okSchema = z.object({ ok: z.boolean() });

function jsonResponse(body: unknown, init?: { status?: number; headers?: Record<string, string> }) {
  return new Response(JSON.stringify(body), {
    status: init?.status ?? 200,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });
}

describe('apiRequest', () => {
  let fetchMock: jest.Mock;

  beforeEach(() => {
    fetchMock = jest.fn();
    global.fetch = fetchMock as unknown as typeof fetch;
    setTokenProvider(() => null);
  });

  it('sends /public/salons with no version prefix', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }));

    await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema, auth: false });

    const [url] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('http://api.test/public/salons');
    expect(url).not.toContain('/api/v1');
  });

  it('sends an /api/v1 path exactly as given', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }));

    await apiRequest({ path: '/api/v1/session', method: 'GET', schema: okSchema });

    expect(fetchMock.mock.calls[0][0]).toBe('http://api.test/api/v1/session');
  });

  it('attaches the bearer token, and never when auth is false', async () => {
    setTokenProvider(() => 'test-token');
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }));

    await apiRequest({ path: '/api/v1/session', method: 'GET', schema: okSchema });
    const authed = (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(authed.Authorization).toBe('Bearer test-token');

    await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema, auth: false });
    const anonymous = (fetchMock.mock.calls[1][1] as RequestInit).headers as Record<string, string>;
    expect(anonymous.Authorization).toBeUndefined();
  });

  it('never sends a BFF key, because a device cannot hold a secret', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }));

    await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema, auth: false });

    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(Object.keys(headers).map((key) => key.toLowerCase())).not.toContain('x-bff-key');
    expect(headers['X-Request-ID']).toMatch(/^m-/);
  });

  it('drops undefined query values and keeps the rest', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }));

    await apiRequest({
      path: '/public/salons',
      method: 'GET',
      schema: okSchema,
      auth: false,
      query: { limit: 50, cursor: undefined, city: 'Chennai' },
    });

    const url = fetchMock.mock.calls[0][0] as string;
    expect(url).toContain('limit=50');
    expect(url).toContain('city=Chennai');
    expect(url).not.toContain('cursor');
  });

  it('maps the one error envelope onto the typed union', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(
        { error: { code: 'rate_limited', message: 'Too many requests', request_id: 'r-1' } },
        { status: 429, headers: { 'Retry-After': '42' } },
      ),
    );

    const result = await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema });

    expect(result.ok).toBe(false);
    if (!result.ok && result.error.kind === 'rateLimited') {
      expect(result.error.retryAfterSeconds).toBe(42);
      expect(result.error.message).toBe('Too many requests');
    } else {
      throw new Error('expected a rateLimited error');
    }
  });

  it('maps each HTTP status onto its own ApiError kind', async () => {
    const cases: readonly { status: number; kind: ApiError['kind'] }[] = [
      { status: 401, kind: 'unauthorized' },
      { status: 403, kind: 'forbidden' },
      { status: 404, kind: 'notFound' },
      { status: 409, kind: 'conflict' },
      { status: 400, kind: 'validation' },
      { status: 422, kind: 'validation' },
      { status: 500, kind: 'server' },
      { status: 503, kind: 'server' },
    ];

    for (const { status, kind } of cases) {
      fetchMock.mockResolvedValueOnce(
        jsonResponse(
          { error: { code: 'x', message: `status ${status}`, request_id: 'r' } },
          { status },
        ),
      );

      const result = await apiRequest({ path: '/api/v1/session', method: 'GET', schema: okSchema });

      expect(result.ok).toBe(false);
      if (!result.ok) {
        expect(result.error.kind).toBe(kind);
      }
    }
  });

  it('times out into a timeout error carrying the timeout it used', async () => {
    jest.useFakeTimers();
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () =>
            reject(new DOMException('Aborted', 'AbortError')),
          );
        }),
    );

    const promise = apiRequest({
      path: '/api/v1/session',
      method: 'GET',
      schema: okSchema,
      timeoutMs: 1000,
    });
    jest.advanceTimersByTime(1000);
    const result = await promise;
    jest.useRealTimers();

    expect(result.ok).toBe(false);
    if (!result.ok && result.error.kind === 'timeout') {
      expect(result.error.timeoutMs).toBe(1000);
    } else {
      throw new Error('expected a timeout error');
    }
  });

  it('reports a caller-cancelled request as cancelled, not as a network failure', async () => {
    const controller = new AbortController();
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () =>
            reject(new DOMException('Aborted', 'AbortError')),
          );
        }),
    );

    const promise = apiRequest({
      path: '/api/v1/session',
      method: 'GET',
      schema: okSchema,
      signal: controller.signal,
    });
    controller.abort();
    const result = await promise;

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe('cancelled');
    }
  });

  it('reports a response that does not match its schema as a decode error', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: 'yes' }));

    const result = await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema });

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe('decode');
    }
  });

  it('reports a transport failure as a network error rather than throwing', async () => {
    fetchMock.mockRejectedValue(new TypeError('Network request failed'));

    const result = await apiRequest({ path: '/public/salons', method: 'GET', schema: okSchema });

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe('network');
    }
  });

  it('throws for a programming error, so it cannot be mistaken for an API refusal', async () => {
    await expect(
      apiRequest({
        path: 'public/salons' as `/${string}`,
        method: 'GET',
        schema: okSchema,
      }),
    ).rejects.toThrow('must start with');
  });
});
