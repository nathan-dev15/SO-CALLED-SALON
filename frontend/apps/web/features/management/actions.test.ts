import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {mutate} from './actions';
import {modules} from './config';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

type Role = keyof typeof modules;

const everyModule = (role: Role) => Object.values(modules[role]);

/** Signs in as `role` with every permission of that role and returns the calls made to module endpoints. */
function signInAs(role: Role, status = 200) {
  const permissions = everyModule(role).flatMap(m => [m.permission, m.writePermission]);
  const fetchMock = stubBackend({
    SESSION_ENDPOINT: {body: {role, permissions}},
    ...Object.fromEntries(everyModule(role).map(m => [m.endpoint, {body: {}, status}])),
  });
  return () =>
    // `backend()` always calls fetch with a URL and an init; the stub only declares the first.
    (fetchMock.mock.calls as unknown as [URL, RequestInit][])
      .map(([url, init]) => ({path: url.pathname.slice(1), init}))
      .filter(call => call.path !== 'SESSION_ENDPOINT')
      .map(({path, init}) => ({path, method: init.method, body: JSON.parse(String(init.body))}));
}

function formOf(values: Record<string, string>) {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
}

/** Calls the server action the way a forged request can: with arguments of any type. */
const call = (role: unknown, slug: unknown, id: unknown, form: unknown) =>
  mutate(role as string, slug as string, id as string | undefined, '', form as FormData);

const service = {name: 'Haircut', price: '500', duration_minutes: '30', category: 'Hair'};
const hours = {day: 'Monday', start: '09:00', end: '18:00'};
const salon = {name: 'Salon', address: '1 Main Road', phone: '9000000000'};
const profile = {name: 'Asha', phone: '9000000000'};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('server action: role and slug', () => {
  it.each([
    ['a role that does not match the session', 'STYLIST', 'availability'],
    ['an unknown role', 'SUPER_ADMIN', 'services'],
    ['a role that is not a string', ['TENANT_ADMIN'], 'services'],
    ['an inherited object key as the role', '__proto__', 'toString'],
    ['a slug outside the role modules', 'TENANT_ADMIN', 'availability'],
    ['an inherited object key as the slug', 'TENANT_ADMIN', 'constructor'],
    ['a slug that only converts to a module name', 'TENANT_ADMIN', ['services']],
  ])('refuses %s', async (_label, role, slug) => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call(role, slug, undefined, formOf(service))).rejects.toThrow('NOT_FOUND');
    expect(writes()).toEqual([]);
  });
});

describe('server action: record id', () => {
  it.each([
    ['an empty string', ''],
    ['more than 64 characters', 'a'.repeat(65)],
    ['a very long string', 'a'.repeat(100_000)],
    ['a path', '../tenants/1'],
    ['a space', 'ab cd'],
    ['a trailing newline', 'abc\n'],
    ['an object', {id: '1'}],
    ['an array', ['1']],
    ['a number', 1],
    ['null', null],
  ])('rejects %s before the backend', async (_label, id) => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'services', id, formOf(service))).resolves.toBe('Invalid request.');
    expect(writes()).toEqual([]);
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it.each(['1', '3f2b8c1e-9d4a-4c7b-8e21-5a6f0b9c1d2e', 'svc_01', 'a'.repeat(64)])('updates record %s', async id => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'services', id, formOf(service))).resolves.toBe('Saved.');
    expect(writes()).toEqual([expect.objectContaining({method: 'PATCH', body: expect.objectContaining({id})})]);
    expect(revalidatePath).toHaveBeenCalledWith('/partner', 'layout');
  });

  it('creates a record when the id is absent', async () => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'services', undefined, formOf(service))).resolves.toBe('Saved.');
    expect(writes()).toEqual([
      {path: 'TENANT_ADMIN_SERVICES_PATH', method: 'POST', body: {values: {name: 'Haircut', price: 500, duration_minutes: 30, category: 'Hair'}}},
    ]);
  });
});

describe('server action: form argument', () => {
  it.each([
    ['nothing', undefined],
    ['a string', 'name=Haircut'],
    ['a plain object', service],
  ])('rejects %s before the backend', async (_label, form) => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'services', '1', form)).resolves.toBe('Invalid request.');
    expect(writes()).toEqual([]);
  });

  it('does not revalidate when the backend refuses the save', async () => {
    signInAs('TENANT_ADMIN', 409);
    await expect(call('TENANT_ADMIN', 'services', '1', formOf(service))).resolves.toBe('A service with this name already exists.');
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('service category', () => {
  it.each(['Hair', 'Skin', 'Nails', 'Spa', 'Grooming'])('sends %s on create and on edit', async category => {
    const writes = signInAs('TENANT_ADMIN');
    for (const id of [undefined, '1']) {
      await expect(call('TENANT_ADMIN', 'services', id, formOf({...service, category}))).resolves.toBe('Saved.');
    }
    const values = {name: 'Haircut', price: 500, duration_minutes: 30, category};
    expect(writes().map(write => write.body.values)).toEqual([values, values]);
  });

  it.each(['Massage', 'hair', 'Hair ', 'Hair,Spa'])('rejects "%s" before the backend', async category => {
    const writes = signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'services', '1', formOf({...service, category}))).resolves.toBe('Invalid choice.');
    expect(writes()).toEqual([]);
  });

  it.each([undefined, '1'])('requires a category (record id %s)', async id => {
    const writes = signInAs('TENANT_ADMIN');
    const {category: _omitted, ...withoutCategory} = service;
    await expect(call('TENANT_ADMIN', 'services', id, formOf(withoutCategory))).resolves.toBe('Check all fields.');
    expect(writes()).toEqual([]);
  });
});

describe('screens the API does not let an owner write', () => {
  // The session claims every permission, so the refusal does not depend on the backend withholding one.
  it.each([
    ['categories', undefined],
    ['categories', '1'],
    ['staff', undefined],
    ['staff', '1'],
  ])('refuses to write %s (record id %s)', async (slug, id) => {
    const fetchMock = stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: [`tenant_admin.${slug}.read`, `tenant_admin.${slug}.write`]}},
    });
    const form = formOf({name: 'Asha', description: 'Cuts', email: 'asha@example.com', role: 'STYLIST'});
    await expect(call('TENANT_ADMIN', slug, id, form)).rejects.toThrow('NOT_FOUND');
    const paths = (fetchMock.mock.calls as unknown as [URL][]).map(([url]) => url.pathname);
    expect(paths.filter(path => path !== '/SESSION_ENDPOINT')).toEqual([]);
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe.each([
  ['TENANT_ADMIN', 'working-hours'],
  ['STYLIST', 'availability'],
] as const)('%s %s', (role, slug) => {
  it.each(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'])('accepts %s', async day => {
    const writes = signInAs(role);
    await expect(call(role, slug, undefined, formOf({...hours, day}))).resolves.toBe('Saved.');
    expect(writes()).toEqual([expect.objectContaining({body: {values: {...hours, day}}})]);
  });

  it.each(['Blursday', 'monday', 'Mon', 'Monday '])('rejects the day "%s" before the backend', async day => {
    const writes = signInAs(role);
    await expect(call(role, slug, '1', formOf({...hours, day}))).resolves.toBe('Invalid choice.');
    expect(writes()).toEqual([]);
  });

  it.each([
    ['before the start', '18:00', '09:00'],
    ['equal to the start', '09:00', '09:00'],
    ['one minute before the start', '09:00', '08:59'],
  ])('rejects an end %s before the backend', async (_label, start, end) => {
    const writes = signInAs(role);
    await expect(call(role, slug, '1', formOf({day: 'Monday', start, end}))).resolves.toBe(
      'End time must be after start time.',
    );
    expect(writes()).toEqual([]);
  });

  it('accepts an end one minute after the start', async () => {
    signInAs(role);
    await expect(call(role, slug, '1', formOf({day: 'Monday', start: '09:00', end: '09:01'}))).resolves.toBe('Saved.');
  });
});

describe.each([
  ['TENANT_ADMIN', 'salon', salon],
  ['STYLIST', 'profile', profile],
] as const)('%s %s holds a single record', (role, slug, values) => {
  it('refuses to create another one', async () => {
    const writes = signInAs(role);
    await expect(call(role, slug, undefined, formOf(values))).resolves.toBe('This screen has one record. Edit it instead.');
    expect(writes()).toEqual([]);
  });

  it('allows an edit', async () => {
    const writes = signInAs(role);
    await expect(call(role, slug, '1', formOf(values))).resolves.toBe('Saved.');
    expect(writes()).toEqual([expect.objectContaining({method: 'PATCH'})]);
  });
});

describe('message for a refused save', () => {
  const stylist = {name: 'Asha', email: 'asha@example.com'};
  const holiday = {name: 'Pongal', date: '2027-01-15'};
  const overlap = 'These hours overlap hours already saved for that day.';
  const invalid = 'The server did not accept these values. Check them and try again.';

  it.each([
    ['TENANT_ADMIN', 'salon', salon, 409, 'This conflicts with an existing record.'],
    ['TENANT_ADMIN', 'branches', salon, 409, 'A branch with this name already exists.'],
    ['TENANT_ADMIN', 'services', service, 409, 'A service with this name already exists.'],
    ['TENANT_ADMIN', 'stylists', stylist, 409, 'This email is already in use, so the stylist was not saved.'],
    ['TENANT_ADMIN', 'holidays', holiday, 409, 'This holiday clashes with an existing holiday or with confirmed appointments on that date.'],
    ['TENANT_ADMIN', 'working-hours', hours, 409, overlap],
    ['STYLIST', 'availability', hours, 409, overlap],
    ['TENANT_ADMIN', 'services', service, 422, invalid],
    ['STYLIST', 'availability', hours, 422, invalid],
    ['STYLIST', 'availability', hours, 403, 'You do not have permission to save this.'],
    ['TENANT_ADMIN', 'stylists', stylist, 422, 'The server did not accept these values. To correct a stylist’s email, deactivate them and invite them at the new address.'],
    ['TENANT_ADMIN', 'services', service, 401, 'Your session has ended. Sign in again.'],
    ['TENANT_ADMIN', 'services', service, 403, 'You do not have permission to save this.'],
    ['TENANT_ADMIN', 'services', service, 404, 'This record no longer exists. Reload the page.'],
    ['TENANT_ADMIN', 'services', service, 429, 'Too many requests. Wait a moment and try again.'],
    ['TENANT_ADMIN', 'services', service, 400, 'Request rejected by backend.'],
    ['TENANT_ADMIN', 'services', service, 500, 'Service unavailable.'],
    ['TENANT_ADMIN', 'services', service, 503, 'Service unavailable.'],
  ] as const)('%s %s: %o answered %i', async (role, slug, values, status, message) => {
    signInAs(role, status);
    await expect(call(role, slug, '1', formOf(values))).resolves.toBe(message);
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe('a stylist refused because editing is switched off', () => {
  it('is told so, only for that code', async () => {
    const off = 'Your salon owner has switched off editing, so this was not saved. Ask the owner to make the change.';
    for (const [code, message] of [['stylist_editing_off', off], ['forbidden', 'You do not have permission to save this.']]) {
      stubBackend({
        SESSION_ENDPOINT: {body: {role: 'STYLIST', permissions: ['stylist.availability.read', 'stylist.availability.write']}},
        STYLIST_AVAILABILITY_PATH: {body: {error: {code}}, status: 403},
      });
      await expect(call('STYLIST', 'availability', '1', formOf(hours))).resolves.toBe(message);
    }
  });
});

describe('field length limits of the backend', () => {
  const holiday = {name: 'Pongal', date: '2027-01-15'};
  const stylist = {name: 'Asha', email: 'asha@example.com'};
  const email = (length: number) => `${'a'.repeat(60)}@${'b'.repeat(length - 65)}.com`;

  const limited = [
    ['TENANT_ADMIN', 'salon', salon, 'name', 120],
    ['TENANT_ADMIN', 'salon', salon, 'phone', 30],
    ['TENANT_ADMIN', 'branches', salon, 'name', 120],
    ['TENANT_ADMIN', 'branches', salon, 'phone', 30],
    ['TENANT_ADMIN', 'services', service, 'name', 120],
    ['TENANT_ADMIN', 'stylists', stylist, 'name', 120],
    ['TENANT_ADMIN', 'holidays', holiday, 'name', 120],
    ['STYLIST', 'profile', profile, 'name', 120],
    ['STYLIST', 'profile', profile, 'phone', 30],
  ] as const;

  it.each(limited)('%s %s (case %#) refuses a value over the limit before the backend', async (role, slug, values, field, limit) => {
    const writes = signInAs(role);
    const form = formOf({...values, [field]: '1'.repeat(limit + 1)});
    await expect(call(role, slug, '1', form)).resolves.toBe(`The ${field} can have at most ${limit} characters.`);
    expect(writes()).toEqual([]);
  });

  it.each(limited)('%s %s (case %#) sends a value at the limit', async (role, slug, values, field, limit) => {
    const writes = signInAs(role);
    // The spaces around it are trimmed, so they do not count.
    const form = formOf({...values, [field]: ` ${'1'.repeat(limit)} `});
    await expect(call(role, slug, '1', form)).resolves.toBe('Saved.');
    expect(writes()[0].body.values[field]).toHaveLength(limit);
  });

  it('counts an emoji as one character, as the backend does', async () => {
    signInAs('TENANT_ADMIN');
    const form = formOf({...service, name: '\u{1F487}'.repeat(120)});
    await expect(call('TENANT_ADMIN', 'services', '1', form)).resolves.toBe('Saved.');
  });

  it.each([
    [254, 'Saved.'],
    [255, 'The email can have at most 254 characters.'],
  ])('handles a stylist email of %i characters', async (length, message) => {
    signInAs('TENANT_ADMIN');
    await expect(call('TENANT_ADMIN', 'stylists', '1', formOf({...stylist, email: email(length)}))).resolves.toBe(message);
  });
});
