import {fireEvent, render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Discover from '../../app/discover/page';
import SalonPage from '../../app/salons/[id]/page';

const salon = {
  id: 'salon-1',
  name: 'Test Salon',
  city: 'Chennai',
  area: 'Adyar',
  description: 'Fixture salon.',
  rating: null,
  services: [{id: 'cut', name: 'Haircut', category: 'Hair', price: 500, minutes: 30}],
  stylists: [],
};
const both = {logo_url: 'https://files.example.test/logo.png', banner_url: 'https://files.example.test/banner.jpg'};

const serve = (images: object) => stubBackend({API_MARKETPLACE_PATH: {body: [{...salon, ...images}]}});
const views = [
  ['the salon card', 2, async () => render(await Discover({searchParams: Promise.resolve({})}))],
  ['the salon page', 1, async () => render(await SalonPage({params: Promise.resolve({id: 'salon-1'})}))],
] as const;
const sources = (container: HTMLElement) => [...container.querySelectorAll('img')].map((img) => img.getAttribute('src'));

beforeEach(() => vi.stubEnv('MARKETPLACE_DEMO', 'false'));

describe.each(views)('images on %s', (_label, level, open) => {
  it('come from our own origin, and the stored addresses are not in the HTML', async () => {
    serve(both);
    const {container} = await open();
    expect(sources(container)).toEqual(['/salon-image/salon-1/banner', '/salon-image/salon-1/logo']);
    expect(container.innerHTML).not.toContain('files.example.test');
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('are decorative, because the name is shown as text beside them', async () => {
    serve(both);
    const {container} = await open();
    expect([...container.querySelectorAll('img')].map((img) => img.getAttribute('alt'))).toEqual(['', '']);
    expect(screen.getByRole('heading', {level, name: 'Test Salon'})).toBeInTheDocument();
  });

  it.each([
    ['logo', {logo_url: both.logo_url, banner_url: null}],
    ['banner', {logo_url: null, banner_url: both.banner_url}],
  ])('can be only a %s', async (kind, images) => {
    serve(images);
    const {container} = await open();
    expect(sources(container)).toEqual([`/salon-image/salon-1/${kind}`]);
  });

  it('are removed when they fail to load, and the space they had is kept', async () => {
    serve(both);
    const {container} = await open();
    const frames = [...container.querySelectorAll('img')].map((img) => img.parentElement);
    expect(frames).toHaveLength(2);
    container.querySelectorAll('img').forEach((img) => fireEvent.error(img));
    expect(sources(container)).toEqual([]);
    for (const frame of frames) expect(frame).toBeInTheDocument();
    expect(screen.getByRole('heading', {level, name: 'Test Salon'})).toBeInTheDocument();
  });

  it('are removed when they failed before the page became interactive', async () => {
    vi.spyOn(HTMLImageElement.prototype, 'complete', 'get').mockReturnValue(true);
    vi.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockReturnValue(0);
    try {
      serve(both);
      expect(sources((await open()).container)).toEqual([]);
    } finally {
      vi.restoreAllMocks();
    }
  });

  it('leave the markup unchanged when there are none', async () => {
    serve({});
    const older = (await open()).container.innerHTML;
    serve({logo_url: null, banner_url: null});
    const none = (await open()).container.innerHTML;
    expect(none).toBe(older);
    expect(none).not.toContain('<img');
    expect(none).not.toContain('salon-image');
  });
});

describe('image loading', () => {
  it('is lazy in the list and immediate on the salon page', async () => {
    serve(both);
    const loading = (container: HTMLElement) => [...container.querySelectorAll('img')].map((img) => img.getAttribute('loading'));
    expect(loading((await views[0][2]()).container)).toEqual(['lazy', 'lazy']);
    expect(loading((await views[1][2]()).container)).toEqual([null, null]);
  });
});

describe('demo data', () => {
  it('still lists its salons, without images', async () => {
    vi.stubEnv('MARKETPLACE_DEMO', 'true');
    const {container} = await views[0][2]();
    expect(screen.getByRole('heading', {name: 'Demo Style Studio'})).toBeInTheDocument();
    expect(sources(container)).toEqual([]);
  });
});
