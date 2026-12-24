/**
 * The error union is the thing both developers switch on, so it is tested first.
 * M-B3b's acceptance criterion: eleven inputs, eleven distinct kinds.
 */

import { isApiError, isRetryable, isSessionEnded, messageFor } from './errors';
import type { ApiError } from './errors';

const requestId = 'm-test-0001';

const everyKind: readonly ApiError[] = [
  { kind: 'unauthorized', message: 'Authentication failed', requestId },
  { kind: 'forbidden', message: 'Not allowed', requestId },
  { kind: 'notFound', message: 'Not found', requestId },
  { kind: 'conflict', code: 'slot_taken', message: 'That slot has gone', requestId },
  { kind: 'validation', message: 'Request validation failed', requestId },
  { kind: 'rateLimited', retryAfterSeconds: 30, message: 'Too many requests', requestId },
  { kind: 'server', status: 500, message: 'Internal error', requestId },
  { kind: 'offline' },
  { kind: 'network' },
  { kind: 'timeout', timeoutMs: 15_000 },
  { kind: 'cancelled' },
  { kind: 'decode', issues: ['rating: expected number'] },
];

describe('the API error union', () => {
  it('covers twelve distinct kinds', () => {
    const kinds = new Set(everyKind.map((error) => error.kind));
    expect(kinds.size).toBe(everyKind.length);
  });

  it('gives every kind a non-empty message', () => {
    for (const error of everyKind) {
      expect(messageFor(error).length).toBeGreaterThan(0);
    }
  });

  it('names the wait in a rate-limited message, because the backend sends Retry-After', () => {
    expect(messageFor({ kind: 'rateLimited', retryAfterSeconds: 30, message: '', requestId })).toContain(
      '30 seconds',
    );
    expect(
      messageFor({ kind: 'rateLimited', retryAfterSeconds: null, message: '', requestId }),
    ).not.toContain('null');
  });

  it("shows the backend's own words for a conflict, which is how a taken slot arrives", () => {
    expect(
      messageFor({ kind: 'conflict', code: 'slot_taken', message: 'That slot has gone', requestId }),
    ).toBe('That slot has gone');
  });

  it('treats only a 401 as the session ending', () => {
    const ended = everyKind.filter(isSessionEnded).map((error) => error.kind);
    expect(ended).toEqual(['unauthorized']);
  });

  it('retries only what could plausibly succeed', () => {
    const retryable = everyKind.filter(isRetryable).map((error) => error.kind);
    expect(retryable.sort()).toEqual(
      ['network', 'offline', 'rateLimited', 'server', 'timeout'].sort(),
    );
  });

  it('recognises its own errors and nothing else', () => {
    expect(isApiError({ kind: 'offline' })).toBe(true);
    expect(isApiError({ kind: 'teapot' })).toBe(false);
    expect(isApiError(new Error('boom'))).toBe(false);
    expect(isApiError(null)).toBe(false);
  });
});
