/**
 * The QueryClient the whole app shares. Tuned for a mid-range Android phone on a slow
 * connection: retry only what could plausibly succeed, and never retry a refusal.
 */

import { QueryClient } from '@tanstack/react-query';

import { isApiError, isRetryable } from '@/lib/api/errors';

const MAX_RETRIES = 2;

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        /**
         * A 401, 403, 404, 409 or a validation error is an answer, not a blip. Retrying one
         * hides a defect and burns the user's rate-limit bucket, which on an untrusted
         * device is shared behind carrier NAT (gap B4).
         */
        retry: (failureCount, error) => {
          if (!isApiError(error)) {
            return false;
          }
          return isRetryable(error) && failureCount < MAX_RETRIES;
        },
        retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8000),
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        /** The device decides nothing; a refetch on focus is cheap and keeps data honest. */
        refetchOnWindowFocus: false,
        refetchOnReconnect: true,
      },
      mutations: {
        /**
         * A mutation is never retried automatically. A booking hold or a confirm must not
         * be sent twice on our initiative: the screen owns the `request_id` and decides.
         */
        retry: false,
      },
    },
  });
}
