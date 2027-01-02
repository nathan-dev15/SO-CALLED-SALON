import {describe, expect, it} from 'vitest';
import {moduleFor} from '../../management/config';
import {ownerNav} from '../nav';
import {readOffers} from './repository';

describe('offers integration', () => {
  it('nav includes Offers under Marketing group', () => {
    const nav = ownerNav(['tenant_admin.offers.read']);
    const marketing = nav.find((g) => g.label === 'Marketing');
    expect(marketing).toBeDefined();
    expect(marketing!.items).toContainEqual(
      expect.objectContaining({slug: 'offers', label: 'Offers', href: '/partner/offers'}),
    );
  });

  it('offers module is in the released config', () => {
    const mod = moduleFor('TENANT_ADMIN', 'offers');
    expect(mod).toBeDefined();
    expect(mod!.label).toBe('Offers');
    expect(mod!.permission).toBe('tenant_admin.offers.read');
  });

  it('readOffers returns sample data', async () => {
    const data = await readOffers('test-token');
    expect(data.services.length).toBeGreaterThan(0);
    expect(data.offers.length).toBeGreaterThan(0);
    expect(data.stylists.length).toBeGreaterThan(0);
  });
});
