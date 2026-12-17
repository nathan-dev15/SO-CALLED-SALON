import {describe, expect, it} from 'vitest';
import {bookingMessage, GENERIC, refusal} from './errors';

const reply = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(typeof body === 'string' ? body : JSON.stringify(body), {status, headers});

describe('bookingMessage', () => {
  it.each([
    [409, 'slot_unavailable', /just taken/],
    [409, 'hold_expired', /expired/],
    [409, 'hold_not_active', /no longer active/],
    [409, 'salon_not_bookable', /not taking bookings/],
    [409, 'own_booking_overlap', /overlaps/],
    [422, 'request_id_reused', /Choose the time again/],
    [422, 'cancel_window_closed', /too late to cancel/],
    [422, 'not_cancellable', /can no longer be cancelled/],
    [422, 'reschedule_not_allowed', /can no longer be rescheduled/],
    [422, 'email_change_not_supported', /cannot be changed/],
  ])('status %i, code %s', (status, code, text) => {
    expect(bookingMessage(status, code)).toMatch(text);
  });

  it('lets a known code win over the status text', () => {
    expect(bookingMessage(409, 'hold_expired')).not.toBe(bookingMessage(409));
  });

  it.each([
    [401, /Sign in again/],
    [403, /not allowed/],
    [404, /could not find/],
    [409, /Availability changed/],
    [422, /not accepted/],
    [429, /Too many requests\. Wait a moment/],
  ])('falls back by status %i', (status, text) => {
    expect(bookingMessage(status, 'something_new')).toMatch(text);
  });

  it.each([500, 502, 503, 418])('uses the general text for status %i', (status) => {
    expect(bookingMessage(status)).toBe(GENERIC);
  });

  it.each([
    [30, 'Try again in 30 seconds.'],
    [61, 'Try again in 2 minutes.'],
  ])('says when to retry after %i seconds', (wait, text) => {
    expect(bookingMessage(429, undefined, wait)).toContain(text);
  });

  it.each([0, -5, 99999])('ignores an unusable Retry-After of %i', (wait) => {
    expect(bookingMessage(429, undefined, wait)).toBe('Too many requests. Wait a moment and try again.');
  });

  it('does not treat object prototype names as codes', () => {
    expect(bookingMessage(422, 'constructor')).toMatch(/not accepted/);
    expect(bookingMessage(422, 'toString')).toMatch(/not accepted/);
  });
});

describe('refusal', () => {
  it('reads the code and never shows the backend message', async () => {
    const result = await refusal(reply(409, {error: {code: 'slot_unavailable', message: 'SELECT secret FROM x', request_id: 'r1'}}));
    expect(result).toEqual({error: 'That time was just taken. Choose another time.', status: 409, code: 'slot_unavailable'});
  });

  it.each([
    ['not JSON', '<html>'],
    ['an empty body', ''],
    ['no error object', {detail: 'x'}],
    ['a code of the wrong type', {error: {code: 42}}],
    ['a code with odd characters', {error: {code: 'Slot<script>'}}],
  ])('survives %s', async (_name, body) => {
    const result = await refusal(reply(422, body));
    expect(result).toEqual({error: bookingMessage(422), status: 422});
  });

  it('reads Retry-After for 429', async () => {
    const result = await refusal(reply(429, {}, {'Retry-After': '45'}));
    expect(result.error).toContain('45 seconds');
  });
});
