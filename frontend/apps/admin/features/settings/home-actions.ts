'use server';
import {revalidatePath} from 'next/cache';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {authorize} from '../management/repository';

// The Super Admin home-page group, saved through the same path as the two-field settings form: a PATCH of the one
// row named `platform` with `{id, values}`. Every value is validated here even though the form also checks, since
// the arguments come from the browser; `authorize(..., true)` enforces the settings write permission.
const HEX = /^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
const heroStyle = z.enum(['light', 'dark']);
const bannerId = z.string().regex(/^[A-Za-z0-9_-]{1,128}$/);

export type HomeValues = {
  home_snow_enabled: boolean;
  home_theme_accent: string;
  home_hero_style: z.infer<typeof heroStyle>;
  home_promo_banner_upload_id: string | null;
};

export async function saveHomeSettings(_previous: string, form: FormData): Promise<string> {
  const {token} = await authorize('SUPER_ADMIN', 'settings', true);
  if (!(form instanceof FormData)) return 'Invalid request.';

  const accentRaw = String(form.get('home_theme_accent') ?? '').trim();
  if (!HEX.test(accentRaw)) return 'Enter a 3- or 6-digit hex colour, for example #d9f76e.';
  const hero = heroStyle.safeParse(form.get('home_hero_style'));
  if (!hero.success) return 'Choose a hero style.';
  const bannerRaw = String(form.get('home_promo_banner_upload_id') ?? '').trim();
  if (bannerRaw && !bannerId.safeParse(bannerRaw).success) return 'The promo banner is invalid. Upload it again.';

  const values: HomeValues = {
    home_snow_enabled: form.get('home_snow_enabled') !== null,
    home_theme_accent: `#${accentRaw.replace('#', '').toLowerCase()}`,
    home_hero_style: hero.data,
    home_promo_banner_upload_id: bannerRaw || null,
  };

  try {
    const response = await backend('SUPER_ADMIN_SETTINGS_PATH', {
      method: 'PATCH',
      headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({id: 'platform', values}),
    });
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return 'Saved.';
    }
    return 'Request rejected by backend.';
  } catch {
    return 'Service unavailable.';
  }
}
