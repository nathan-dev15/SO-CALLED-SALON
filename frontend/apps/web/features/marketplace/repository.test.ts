import {afterEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {getMarketplace} from './repository';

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
  const badCategory = {...salon, id: 'salon-2', name: 'Bridal Studio', services: [{...salon.services[0], category: 'Bridal'}]};
  const spyOnWarn = () => vi.spyOn(console, 'warn').mockImplementation(() => {});

  afterEach(() => vi.restoreAllMocks());

  it('skips only the invalid record and keeps the rest in order', async () => {
    spyOnWarn();
    const third = {...salon, id: 'salon-3'};
    withMarketplace([salon, badCategory, third]);
    await expect(getMarketplace()).resolves.toEqual({salons: [salon, third], demo: false, error: false});
  });

  it('logs which record was skipped and why, without its contents', async () => {
    const warn = spyOnWarn();
    withMarketplace([salon, badCategory]);
    await getMarketplace();
    expect(warn.mock.calls).toEqual([['Marketplace record 1 (id salon-2) skipped: services.0.category invalid_value']]);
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
    withMarketplace([badCategory]);
    await expect(getMarketplace()).resolves.toEqual({salons: [], demo: false, error: true});
  });

  it('treats an empty list as no salons, not as an error', async () => {
    withMarketplace([]);
    await expect(getMarketplace()).resolves.toEqual({salons: [], demo: false, error: false});
  });
});
