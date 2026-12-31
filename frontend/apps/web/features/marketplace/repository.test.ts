import {afterEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {getMarketplace, getSalonImageUrl} from './repository';

const salon = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: 'Fixture salon.',
  rating: 4.5,
  services: [{id: 'cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
  stylists: [],
};

const withMarketplace = (body: unknown, status?: number) => {
  vi.stubEnv('MARKETPLACE_DEMO', 'false');
  return stubBackend({API_MARKETPLACE_PATH: {body, status}});
};

describe('marketplace response parsing', () => {
  it('returns the salons from a valid response', async () => {
    withMarketplace([salon]);
    await expect(getMarketplace()).resolves.toEqual({salons: [salon], demo: false, error: false});
  });

  it.each([
    ['is not a list', {salons: []}, 200],
    ['has an error status', [salon], 500],
  ])('reports an error when the response %s', async (_label, body, status) => {
    withMarketplace(body, status);
    await expect(getMarketplace()).resolves.toEqual({salons: [], demo: false, error: true});
  });
});

describe('marketplace bad records', () => {
  const badPrice = {...salon, id: 'salon-2', name: 'Bridal Studio', services: [{...salon.services[0], price: -1}]};
  const spyOnWarn = () => vi.spyOn(console, 'warn').mockImplementation(() => {});

  afterEach(() => vi.restoreAllMocks());

  it('skips only the invalid record and keeps the rest in order', async () => {
    spyOnWarn();
    const third = {...salon, id: 'salon-3'};
    withMarketplace([salon, badPrice, third]);
    await expect(getMarketplace()).resolves.toEqual({salons: [salon, third], demo: false, error: false});
  });

  it('keeps a salon whose service is in a category added later', async () => {
    const bridal = {...salon, services: [{...salon.services[0], category: 'Bridal'}]};
    withMarketplace([bridal]);
    await expect(getMarketplace()).resolves.toEqual({salons: [bridal], demo: false, error: false});
  });

  it('logs which record was skipped and why, without its contents', async () => {
    const warn = spyOnWarn();
    withMarketplace([salon, badPrice]);
    await getMarketplace();
    expect(warn.mock.calls).toEqual([['Marketplace record 1 (id salon-2) skipped: services.0.price too_small']]);
  });

  it.each([
    ['is not an object', null],
    ['has an unsafe id', {...salon, id: '../admin\nforged log line'}],
  ])('logs only the position when a record %s', async (_label, record) => {
    const warn = spyOnWarn();
    withMarketplace([record, salon]);
    await expect(getMarketplace()).resolves.toMatchObject({salons: [salon], error: false});
    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn.mock.lastCall?.[0]).toMatch(/^Marketplace record 0 skipped: /);
    expect(warn.mock.lastCall?.[0]).not.toContain('forged');
  });

  it('reports an error when no record is valid', async () => {
    spyOnWarn();
    withMarketplace([badPrice]);
    await expect(getMarketplace()).resolves.toEqual({salons: [], demo: false, error: true});
  });

  it('treats an empty list as no salons, not as an error', async () => {
    withMarketplace([]);
    await expect(getMarketplace()).resolves.toEqual({salons: [], demo: false, error: false});
  });
});

describe('salon images', () => {
  const logo = 'https://files.example.test/logo.png';

  it('tells pages which images exist but never their addresses, which would reach the page HTML', async () => {
    withMarketplace([{...salon, logo_url: logo, banner_url: null}]);
    const data = await getMarketplace();
    expect(data.salons[0]).toMatchObject({id: 'salon-1', has_logo: true});
    expect(data.salons[0].has_banner).toBeUndefined();
    expect(JSON.stringify(data)).not.toContain('files.example.test');
  });

  it('looks one address up from the single salon, not from the whole list', async () => {
    withMarketplace([]);
    const fetchMock = stubBackend({'API_MARKETPLACE_PATH/salon-1': {body: {...salon, logo_url: logo, banner_url: null}}});
    await expect(getSalonImageUrl('salon-1', 'logo')).resolves.toBe(logo);
    await expect(getSalonImageUrl('salon-1', 'banner')).resolves.toBeNull();
    expect(fetchMock.mock.calls.map(([url]) => new URL(String(url)).pathname)).toEqual(Array(2).fill('/API_MARKETPLACE_PATH/salon-1'));
  });

  it('has no images in the demo data, and asks the backend for nothing', async () => {
    const fetchMock = withMarketplace([]);
    vi.stubEnv('MARKETPLACE_DEMO', 'true');
    await expect(getSalonImageUrl('demo-studio', 'logo')).resolves.toBeNull();
    const {salons, demo} = await getMarketplace();
    expect(demo).toBe(true);
    expect(salons.some((item) => item.has_logo || item.has_banner)).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
