import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {saveHomeSettings} from './home-actions';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/cache', () => ({revalidatePath}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
}));

const session = {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.write']};
const backendWith = (reply: object = session) =>
  stubBackend({SESSION_ENDPOINT: {body: reply}, SUPER_ADMIN_SETTINGS_PATH: {body: {}}});

const formOf = (values: Record<string, string>) => {
  const form = new FormData();
  for (const [name, value] of Object.entries(values)) form.set(name, value);
  return form;
};

type Call = [URL, RequestInit];
const sent = (fetchMock: ReturnType<typeof backendWith>) => {
  const [url, init] = fetchMock.mock.calls[1] as unknown as Call;
  return {path: url.pathname.slice(1), method: init.method, body: JSON.parse(String(init.body))};
};

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
});

describe('saveHomeSettings', () => {
  it('patches the platform row with the four home fields', async () => {
    const fetchMock = backendWith();
    const form = formOf({home_snow_enabled: 'on', home_theme_accent: '#D9F76E', home_hero_style: 'dark', home_promo_banner_upload_id: 'abc-123_X'});
    await expect(saveHomeSettings('', form)).resolves.toBe('Saved.');
    expect(sent(fetchMock)).toEqual({
      path: 'SUPER_ADMIN_SETTINGS_PATH',
      method: 'PATCH',
      body: {id: 'platform', values: {home_snow_enabled: true, home_theme_accent: '#d9f76e', home_hero_style: 'dark', home_promo_banner_upload_id: 'abc-123_X'}},
    });
    expect(revalidatePath).toHaveBeenCalledWith('/dashboard', 'layout');
  });

  it('treats a missing snow checkbox as false and a blank banner as null, and accepts a 3-digit hex without a hash', async () => {
    const fetchMock = backendWith();
    const form = formOf({home_theme_accent: 'abc', home_hero_style: 'light', home_promo_banner_upload_id: ''});
    await expect(saveHomeSettings('', form)).resolves.toBe('Saved.');
    expect(sent(fetchMock).body).toEqual({id: 'platform', values: {home_snow_enabled: false, home_theme_accent: '#abc', home_hero_style: 'light', home_promo_banner_upload_id: null}});
  });

  it.each(['', 'xyz', '#12', '#1234', 'd9f76ez'])('refuses the accent %j before the backend', async (accent) => {
    const fetchMock = backendWith();
    const form = formOf({home_theme_accent: accent, home_hero_style: 'dark'});
    await expect(saveHomeSettings('', form)).resolves.toMatch(/hex colour/);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it.each(['', 'bright', 'Light'])('refuses the hero style %j before the backend', async (hero) => {
    const fetchMock = backendWith();
    const form = formOf({home_theme_accent: '#d9f76e', home_hero_style: hero});
    await expect(saveHomeSettings('', form)).resolves.toBe('Choose a hero style.');
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('refuses a banner id with illegal characters before the backend', async () => {
    const fetchMock = backendWith();
    const form = formOf({home_theme_accent: '#d9f76e', home_hero_style: 'dark', home_promo_banner_upload_id: '../secret'});
    await expect(saveHomeSettings('', form)).resolves.toMatch(/promo banner is invalid/);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('404s (NOT_FOUND) a session without the settings write permission', async () => {
    const fetchMock = backendWith({role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.settings.read']});
    await expect(saveHomeSettings('', formOf({home_theme_accent: '#d9f76e', home_hero_style: 'dark'}))).rejects.toThrow('NOT_FOUND');
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});
