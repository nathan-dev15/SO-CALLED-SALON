import {describe, expect, it} from 'vitest';
import {salonSchema, withoutImageAddresses} from './model';

const record = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: '',
  rating: null,
  services: [],
  stylists: [],
};
const logo = 'https://files.example.test/logo.png';
const banner = 'https://files.example.test/banner.jpg';

describe('salon images in the public record', () => {
  it('accepts both addresses', () => {
    expect(salonSchema.parse({...record, logo_url: logo, banner_url: banner})).toMatchObject({logo_url: logo, banner_url: banner});
  });

  it.each([
    ['left out by an older API', {}],
    ['null', {logo_url: null, banner_url: null}],
    ['empty text', {logo_url: '', banner_url: ''}],
    ['not text', {logo_url: 7, banner_url: {url: banner}}],
    ['not a web address', {logo_url: 'logo.png', banner_url: 'javascript:alert(1)'}],
  ])('keeps the salon, with no image, when they are %s', (_label, images) => {
    const parsed = salonSchema.safeParse({...record, ...images});
    expect(parsed.success).toBe(true);
    expect(parsed.data?.logo_url ?? null).toBeNull();
    expect(parsed.data?.banner_url ?? null).toBeNull();
  });

  it('does not lose a good image because the other is malformed', () => {
    const parsed = salonSchema.parse({...record, logo_url: logo, banner_url: 7});
    const salon = withoutImageAddresses(parsed);
    expect(salon).toMatchObject({id: 'salon-1', has_logo: true});
    expect(salon.has_banner).toBeUndefined();
  });
});
