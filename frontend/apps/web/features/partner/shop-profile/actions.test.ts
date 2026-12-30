import {beforeEach, describe, expect, it, vi} from 'vitest';
import {LOGO_ID, SALON_ID, SPA_ID, salonBody} from '../../../../../test/shop-profile';
import {stubBackend} from '../../../../../test/stub-backend';
import {saveShopProfile} from './actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  redirect: (to: string) => {throw new Error(`REDIRECT ${to}`);},
  notFound: () => {throw new Error('NOT_FOUND');},
}));

const owner = {role: 'TENANT_ADMIN', permissions: ['tenant_admin.salon.read', 'tenant_admin.salon.write']};
const start = (session: object = owner, status = 200, body: unknown = salonBody()) =>
  stubBackend({SESSION_ENDPOINT: {body: session}, TENANT_ADMIN_SALON_PATH: {body, status}});
const sent = (fetchMock: ReturnType<typeof stubBackend>) =>
  (fetchMock.mock.calls as unknown as [URL, RequestInit][]).filter(([url]) => url.pathname === '/TENANT_ADMIN_SALON_PATH');

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('who may save the shop profile', () => {
  it.each([
    ['another role', {role: 'STYLIST', permissions: owner.permissions}],
    ['an owner without write permission', {role: 'TENANT_ADMIN', permissions: ['tenant_admin.salon.read']}],
  ])('refuses %s without calling the salon route', async (_who, session) => {
    const calls = start(session);
    await expect(saveShopProfile(SALON_ID, {name: 'New'})).rejects.toThrow('NOT_FOUND');
    expect(sent(calls)).toHaveLength(0);
  });
  // Answered, not thrown: a "not found" would replace the page and lose what the owner typed.
  const signInAgain = {ok: false, signIn: true, message: 'We could not confirm your sign-in. What you typed is still here.'};
  it('asks a visitor, whose sign-in cookie has expired, to sign in again', async () => {
    jar.get.mockReturnValue(undefined);
    const calls = start();
    expect(await saveShopProfile(SALON_ID, {name: 'New'})).toEqual(signInAgain);
    expect(calls).not.toHaveBeenCalled();
  });
  it('asks the same of a session the API no longer accepts', async () => {
    const calls = stubBackend({SESSION_ENDPOINT: {body: {}, status: 401}, TENANT_ADMIN_SALON_PATH: {body: salonBody()}});
    expect(await saveShopProfile(SALON_ID, {name: 'New'})).toEqual(signInAgain);
    expect(sent(calls)).toHaveLength(0);
    expect(revalidatePath).not.toHaveBeenCalled();
  });
  it('sends an owner with a temporary password to change it', async () => {
    const calls = start({...owner, must_change_password: true});
    await expect(saveShopProfile(SALON_ID, {name: 'New'})).rejects.toThrow('REDIRECT /password/change');
    expect(sent(calls)).toHaveLength(0);
  });
});

describe('saving the shop profile', () => {
  it('sends only the given values, trimmed, and refreshes the page', async () => {
    const calls = start();
    const result = await saveShopProfile(SALON_ID, {name: '  New name ', postal_code: '600 021', chairs: '12', category_id: SPA_ID, logo_upload_id: LOGO_ID, banner_upload_id: ''});
    expect(result).toEqual({ok: true, message: 'Your shop profile is saved.'});
    const [, init] = sent(calls)[0]!;
    expect(init.method).toBe('PATCH');
    expect(new Headers(init.headers).get('authorization')).toBe('Bearer test-token');
    expect(JSON.parse(String(init.body))).toEqual({
      id: SALON_ID,
      values: {name: 'New name', postal_code: '600021', chairs: 12, category_id: SPA_ID, logo_upload_id: LOGO_ID, banner_upload_id: ''},
    });
    expect(revalidatePath).toHaveBeenCalledWith('/partner/salon');
  });

  it('sends 0 chairs for an empty box', async () => {
    const calls = start();
    await saveShopProfile(SALON_ID, {chairs: ''});
    expect(JSON.parse(String(sent(calls)[0]![1].body)).values).toEqual({chairs: 0});
  });

  it.each([
    [{name: '  '}, 'name', 'Enter the shop name.'],
    [{name: 'x'.repeat(121)}, 'name', 'Use at most 120 characters.'],
    [{phone: '1'.repeat(31)}, 'phone', 'Use at most 30 characters.'],
    [{address: 'x'.repeat(501)}, 'address', 'Use at most 500 characters.'],
    [{category_id: ''}, 'category_id', 'Choose a category from the list.'],
    [{postal_code: '060002'}, 'postal_code', 'Enter a PIN code of six digits that does not start with 0.'],
    [{postal_code: '60002'}, 'postal_code', 'Enter a PIN code of six digits that does not start with 0.'],
    [{chairs: '201'}, 'chairs', 'Enter a whole number from 0 to 200, or leave it empty.'],
    [{chairs: '2.5'}, 'chairs', 'Enter a whole number from 0 to 200, or leave it empty.'],
    [{chairs: '-1'}, 'chairs', 'Enter a whole number from 0 to 200, or leave it empty.'],
  ])('refuses %o before any save', async (changes, field, message) => {
    const calls = start();
    expect(await saveShopProfile(SALON_ID, changes)).toMatchObject({ok: false, errors: {[field]: message}});
    expect(sent(calls)).toHaveLength(0);
  });

  it.each([
    ['an unknown field', SALON_ID, {owner_id: 'x'}],
    ['an upload id that is not one', SALON_ID, {logo_upload_id: 'https://evil.test/x.png'}],
    ['no values', SALON_ID, {}],
    ['a value that is not an object', SALON_ID, null],
    ['a bad salon id', '../other', {name: 'New'}],
  ])('refuses %s', async (_what, id, changes) => {
    const calls = start();
    expect(await saveShopProfile(id, changes)).toMatchObject({ok: false});
    expect(sent(calls)).toHaveLength(0);
  });

  it.each([
    [422, 'category_not_available', {errors: {category_id: 'This category is no longer available. Choose another one.'}}],
    [422, 'image_not_available', {message: 'The logo or banner could not be used. Choose the image again.'}],
    [422, 'validation_error', {message: 'The server did not accept these details. Check them and try again.'}],
    [401, 'unauthenticated', {message: 'Your session has ended. Sign in again.'}],
    [403, 'forbidden', {message: 'You do not have permission to save this.'}],
    [404, 'not_found', {message: 'This shop could not be found. Reload the page.'}],
    [429, 'rate_limited', {message: 'Too many requests. Wait a moment and try again.'}],
    [503, 'error', {message: 'The service is unavailable. Try again in a moment.'}],
  ])('words a %i %s', async (status, code, expected) => {
    start(owner, status, {error: {code, message: 'internal wording'}});
    const result = await saveShopProfile(SALON_ID, {name: 'New'});
    expect(result).toMatchObject({ok: false, ...expected});
    expect(JSON.stringify(result)).not.toContain('internal wording');
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('says so when the API cannot be reached', async () => {
    const calls = start();
    calls.mockImplementation(async (input) => {
      if (String(input).includes('SESSION_ENDPOINT')) return Response.json(owner);
      throw new TypeError('down');
    });
    expect(await saveShopProfile(SALON_ID, {name: 'New'})).toEqual({ok: false, message: 'The service is unavailable. Try again in a moment.'});
  });
});
