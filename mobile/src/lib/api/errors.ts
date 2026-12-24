/**
 * The typed error union every screen switches on.
 *
 * The members are the closed code set in `app/core/errors.py` plus the four failures that
 * happen before an HTTP status exists. Screens never string-match a message.
 */

export interface ApiErrorBase {
  /** The backend's own message. Already safe to show; it never repeats the input. */
  readonly message: string;
  /** `X-Request-ID`, so a defect report can name the request the backend logged. */
  readonly requestId: string | null;
}

export type ApiError =
  | ({ readonly kind: 'unauthorized' } & ApiErrorBase)
  | ({ readonly kind: 'forbidden' } & ApiErrorBase)
  | ({ readonly kind: 'notFound' } & ApiErrorBase)
  | ({ readonly kind: 'conflict'; readonly code: string } & ApiErrorBase)
  | ({ readonly kind: 'validation' } & ApiErrorBase)
  | ({ readonly kind: 'rateLimited'; readonly retryAfterSeconds: number | null } & ApiErrorBase)
  | ({ readonly kind: 'server'; readonly status: number } & ApiErrorBase)
  /** The request never left the device. */
  | { readonly kind: 'offline' }
  /** It left and failed in transit. */
  | { readonly kind: 'network' }
  | { readonly kind: 'timeout'; readonly timeoutMs: number }
  | { readonly kind: 'cancelled' }
  /** The response did not match its Zod schema: a contract drift, not a user error. */
  | { readonly kind: 'decode'; readonly issues: readonly string[] };

export type ApiErrorKind = ApiError['kind'];

export function isApiError(value: unknown): value is ApiError {
  if (typeof value !== 'object' || value === null || !('kind' in value)) {
    return false;
  }
  const { kind } = value as { kind: unknown };
  return (
    kind === 'unauthorized' ||
    kind === 'forbidden' ||
    kind === 'notFound' ||
    kind === 'conflict' ||
    kind === 'validation' ||
    kind === 'rateLimited' ||
    kind === 'server' ||
    kind === 'offline' ||
    kind === 'network' ||
    kind === 'timeout' ||
    kind === 'cancelled' ||
    kind === 'decode'
  );
}

/** True when the user must sign in again. The shell acts on this; screens do not. */
export function isSessionEnded(error: ApiError): boolean {
  return error.kind === 'unauthorized';
}

/** True when retrying the same request unchanged could plausibly succeed. */
export function isRetryable(error: ApiError): boolean {
  switch (error.kind) {
    case 'offline':
    case 'network':
    case 'timeout':
    case 'server':
    case 'rateLimited':
      return true;
    case 'unauthorized':
    case 'forbidden':
    case 'notFound':
    case 'conflict':
    case 'validation':
    case 'cancelled':
    case 'decode':
      return false;
  }
}

/**
 * The one place user-visible error copy lives. A screen adds a sentence only for a case
 * specific to it — an expired hold, a slot someone else took — and never rewrites these.
 */
export function messageFor(error: ApiError): string {
  switch (error.kind) {
    case 'unauthorized':
      return 'Your session has ended. Please sign in again.';
    case 'forbidden':
      return 'This account does not have access to that.';
    case 'notFound':
      return 'That is no longer available.';
    case 'conflict':
      return error.message;
    case 'validation':
      return error.message;
    case 'rateLimited':
      return error.retryAfterSeconds === null
        ? 'Too many requests. Please wait a moment and try again.'
        : `Too many requests. Please try again in ${error.retryAfterSeconds} seconds.`;
    case 'server':
      return 'Something went wrong at our end. Please try again.';
    case 'offline':
      return 'You appear to be offline. Check your connection and try again.';
    case 'network':
      return 'We could not reach the salon service. Please try again.';
    case 'timeout':
      return 'That took too long. Please try again.';
    case 'cancelled':
      return 'Cancelled.';
    case 'decode':
      return 'We received an unexpected response. Please try again.';
  }
}
