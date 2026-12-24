/**
 * The only HTTP path in the app. Kavya and Manoj call this and nothing else.
 *
 * Two facts from the Phase 0 audit shape it:
 *
 * 1. `GET /public/salons` is NOT under `/api/v1` — its router is `APIRouter(prefix="/public")`.
 *    Everything else we call is under `/api/v1`. So `path` is a full path from the host root
 *    and the client never prepends a version segment.
 * 2. There is exactly one error envelope, with a closed code set, so the error union in
 *    `./errors` can be exhaustive instead of string-matching in screens.
 *
 * No `X-BFF-Key` is ever sent: a device cannot hold a secret, and anything in the bundle is
 * public. See gap B4 in `docs/MOBILE_API_MAPPING.md`.
 */

import type { ZodType } from 'zod';

import { errorEnvelopeSchema } from '@/lib/schemas/common';

import type { ApiError } from './errors';

export type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'DELETE';

export type QueryValue = string | number | boolean | undefined;

export interface ApiRequest<TOut> {
  /**
   * Full path from the host root, e.g. `/api/v1/booking/holds` or `/public/salons`.
   * The client adds no prefix: `/public/*` genuinely has none.
   */
  readonly path: `/${string}`;
  readonly method: HttpMethod;
  /** Every response is parsed. There is no untyped escape hatch. */
  readonly schema: ZodType<TOut>;
  readonly body?: unknown;
  readonly query?: Readonly<Record<string, QueryValue>>;
  /**
   * Attach the bearer token. Default true. Set false only for `/public/*` and the
   * pre-session `/api/v1/auth/*` routes.
   */
  readonly auth?: boolean;
  readonly signal?: AbortSignal;
  /** Default {@link DEFAULT_TIMEOUT_MS}. */
  readonly timeoutMs?: number;
}

export type ApiResult<T> =
  | { readonly ok: true; readonly data: T; readonly requestId: string | null }
  | { readonly ok: false; readonly error: ApiError };

export const DEFAULT_TIMEOUT_MS = 15_000;

// ---------------------------------------------------------------------------
// Configuration the shell owns. Screens never touch any of it.
// ---------------------------------------------------------------------------

/**
 * A base URL is not a secret, so it travels as a public env var. Never put a key here:
 * anything shipped to a device can be extracted.
 */
function baseUrl(): string {
  const configured = process.env.EXPO_PUBLIC_API_URL;
  if (configured === undefined || configured === '') {
    throw new Error(
      'EXPO_PUBLIC_API_URL is not set. Copy mobile/.env.example to mobile/.env.local.',
    );
  }
  return configured.replace(/\/+$/, '');
}

type TokenProvider = () => string | null;

let tokenProvider: TokenProvider = () => null;
let unauthorizedHandler: (() => void) | null = null;

/**
 * The session store injects the token here, so the client never imports the store and the
 * store never imports the client's internals. The token is never passed to a screen.
 */
export function setTokenProvider(provider: TokenProvider): void {
  tokenProvider = provider;
}

/** The shell registers one handler; it signs out and routes to sign-in. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

// ---------------------------------------------------------------------------
// Request
// ---------------------------------------------------------------------------

function buildUrl(path: string, query?: Readonly<Record<string, QueryValue>>): string {
  if (!path.startsWith('/')) {
    // A programming error, not an API refusal: fail loudly rather than returning ok:false.
    throw new Error(`api path must start with "/": received ${path}`);
  }
  const url = `${baseUrl()}${path}`;
  if (query === undefined) {
    return url;
  }
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) {
      params.append(key, String(value));
    }
  }
  const search = params.toString();
  return search === '' ? url : `${url}?${search}`;
}

function newRequestId(): string {
  // Correlates a device request with the backend's log. Not a security token.
  const random = Math.random().toString(36).slice(2, 10);
  return `m-${Date.now().toString(36)}-${random}`;
}

function retryAfter(headers: Headers): number | null {
  const raw = headers.get('Retry-After');
  if (raw === null) {
    return null;
  }
  const seconds = Number.parseInt(raw, 10);
  return Number.isFinite(seconds) ? seconds : null;
}

async function toApiError(response: Response, requestId: string | null): Promise<ApiError> {
  let code = '';
  let message = '';
  try {
    const parsed = errorEnvelopeSchema.safeParse(await response.json());
    if (parsed.success) {
      code = parsed.data.error.code;
      message = parsed.data.error.message;
    }
  } catch {
    // A body that is not JSON: fall through to the status-based default below.
  }
  const base = {
    message: message === '' ? 'Request failed' : message,
    requestId,
  };

  switch (response.status) {
    case 401:
      return { kind: 'unauthorized', ...base };
    case 403:
      return { kind: 'forbidden', ...base };
    case 404:
      return { kind: 'notFound', ...base };
    case 409:
      return { kind: 'conflict', code, ...base };
    case 400:
    case 422:
      return { kind: 'validation', ...base };
    case 429:
      return {
        kind: 'rateLimited',
        retryAfterSeconds: retryAfter(response.headers),
        ...base,
      };
    default:
      return { kind: 'server', status: response.status, ...base };
  }
}

function toTransportError(cause: unknown, timedOut: boolean, timeoutMs: number): ApiError {
  if (timedOut) {
    return { kind: 'timeout', timeoutMs };
  }
  if (cause instanceof DOMException && cause.name === 'AbortError') {
    return { kind: 'cancelled' };
  }
  if (cause instanceof Error && cause.name === 'AbortError') {
    return { kind: 'cancelled' };
  }
  // React Native's fetch rejects with a TypeError for both "no connection" and "failed in
  // transit", and does not distinguish them. We report the honest, weaker answer.
  return { kind: 'network' };
}

/**
 * Never throws for an API refusal; it returns `{ok: false}`. It throws only for a
 * programming error, such as a path that is not absolute or a missing base URL.
 */
export async function apiRequest<TOut>(req: ApiRequest<TOut>): Promise<ApiResult<TOut>> {
  const timeoutMs = req.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const url = buildUrl(req.path, req.query);
  const requestId = newRequestId();

  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onCallerAbort = (): void => controller.abort();
  req.signal?.addEventListener('abort', onCallerAbort);

  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-Request-ID': requestId,
  };
  if (req.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (req.auth !== false) {
    const token = tokenProvider();
    if (token !== null) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method: req.method,
      headers,
      body: req.body === undefined ? undefined : JSON.stringify(req.body),
      signal: controller.signal,
    });
  } catch (cause) {
    return { ok: false, error: toTransportError(cause, timedOut, timeoutMs) };
  } finally {
    clearTimeout(timer);
    req.signal?.removeEventListener('abort', onCallerAbort);
  }

  const responseId = response.headers.get('X-Request-ID') ?? requestId;

  if (!response.ok) {
    const error = await toApiError(response, responseId);
    if (error.kind === 'unauthorized') {
      unauthorizedHandler?.();
    }
    return { ok: false, error };
  }

  let payload: unknown = null;
  if (response.status !== 204) {
    try {
      payload = await response.json();
    } catch {
      return {
        ok: false,
        error: { kind: 'decode', issues: ['the response body was not valid JSON'] },
      };
    }
  }

  const parsed = req.schema.safeParse(payload);
  if (!parsed.success) {
    return {
      ok: false,
      error: {
        kind: 'decode',
        issues: parsed.error.issues.map((issue) => `${issue.path.join('.')}: ${issue.message}`),
      },
    };
  }

  return { ok: true, data: parsed.data, requestId: responseId };
}

/**
 * For TanStack Query, which wants a rejected promise. Rejects with an {@link ApiError},
 * so `useQuery<T, ApiError>` is correctly typed and `QueryView` can switch on `kind`.
 */
export function apiQueryFn<TOut>(req: ApiRequest<TOut>): () => Promise<TOut> {
  return async () => {
    const result = await apiRequest(req);
    if (!result.ok) {
      throw result.error;
    }
    return result.data;
  };
}
