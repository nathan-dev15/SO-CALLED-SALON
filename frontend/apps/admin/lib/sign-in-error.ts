import 'server-only';
import {z} from 'zod';

/**
 * Turns a refused sign-in into something the page can show. The backend answers every error with
 * `{"error":{"code","message","request_id"}}` (backend/app/core/errors.py) and puts `Retry-After`
 * on a 429 (backend/app/core/rate_limit.py). Before this module the page read none of it and said
 * "that did not work" to everything, so a locked-out operator was told to check their password.
 *
 * The server's own `message` is never shown: it is written for developers, and rendering a string
 * the server chose is a surface we do not need. Our wording is chosen here, from `code` and status.
 */
export type SignInResult = {
  /** What the operator reads. */
  message: string;
  /** The backend's `request_id`, to quote in a support report. Shown apart from the message. */
  reference?: string;
  /** Seconds to wait, from `Retry-After`, when the limiter refused the attempt. */
  retryAfter?: number;
};

// The body is untrusted: `code` is capped to a short identifier and `request_id` to an opaque token,
// so neither can carry markup or a long payload into the page.
const body = z.object({
  error: z.object({
    code: z.string().regex(/^[a-z_]{1,40}$/),
    request_id: z
      .string()
      .regex(/^[A-Za-z0-9-]{1,64}$/)
      .optional(),
  }),
});

/** Every credential failure gives this one message: naming the factor that failed would tell a
 * stranger whether the account exists, and would confirm a stolen password to whoever holds it. */
const REFUSED =
  'Email, password or code was not accepted. Each code lasts 30 seconds, so take a fresh one from your authenticator app.';
const UNAVAILABLE =
  'Sign-in is temporarily unavailable. This is not a problem with your details — try again shortly.';

/** Seconds from `Retry-After`, when it is a sane whole number of seconds. */
function waitSeconds(response: Response): number | undefined {
  const raw = response.headers.get('Retry-After');
  if (raw === null) return undefined;
  const seconds = Number(raw);
  return Number.isInteger(seconds) && seconds > 0 && seconds <= 3600 ? seconds : undefined;
}

export async function signInFailure(response: Response): Promise<SignInResult> {
  const parsed = body.safeParse(await response.json().catch(() => null));
  const reference = parsed.success ? parsed.data.error.request_id : undefined;
  const code = parsed.success ? parsed.data.error.code : '';
  if (response.status === 429 || code === 'rate_limited') {
    const retryAfter = waitSeconds(response);
    return {
      message: retryAfter
        ? `Too many sign-in attempts. Try again in ${retryAfter} seconds.`
        : 'Too many sign-in attempts. Wait a minute, then try once more.',
      reference,
      retryAfter,
    };
  }
  if (response.status === 503 || code === 'unavailable') return {message: UNAVAILABLE, reference};
  return {message: REFUSED, reference};
}
