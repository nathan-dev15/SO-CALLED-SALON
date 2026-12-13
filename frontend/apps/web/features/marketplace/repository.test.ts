import {describe, expect, it, vi} from 'vitest';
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
