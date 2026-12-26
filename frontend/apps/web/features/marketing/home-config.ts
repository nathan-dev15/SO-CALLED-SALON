import 'server-only';
import {cache} from 'react';
import {z} from 'zod';
import {backend} from '../../lib/backend';

/** What the Super Admin can change on the home page: `GET /public/home-config`. */
const schema = z.object({
  snow_enabled: z.boolean(),
  theme: z.object({
    accent: z.string().regex(/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/),
    hero_style: z.enum(['light', 'dark']),
  }),
  promo_banner_url: z.url({protocol: /^https?$/}).nullable(),
});

export type HomeConfig = z.infer<typeof schema>;

export const defaultHomeConfig: HomeConfig = {snow_enabled: true, theme: {accent: '#d9f76e', hero_style: 'light'}, promo_banner_url: null};

/** The home page always renders: any failure to read the settings gives the default look. */
export const getHomeConfig = cache(async (): Promise<HomeConfig> => {
  try {
    const response = await backend('API_HOME_CONFIG_PATH');
    if (!response.ok) return defaultHomeConfig;
    return schema.parse(await response.json());
  } catch {
    return defaultHomeConfig;
  }
});

function luminance(hex: string): number {
  const full = hex.length === 4 ? [...hex.slice(1)].map((c) => c + c).join('') : hex.slice(1);
  const [r, g, b] = [0, 2, 4].map((i) => {
    const value = parseInt(full.slice(i, i + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/**
 * The accent as CSS variables, with text colours that stay readable whatever colour is chosen.
 *
 * Each sheet applies only to a page asking for its colour: the browser keeps earlier sheets after a change of
 * accent, and they must not win over the new one.
 */
export function themeCss(accent: string): string {
  const ink = '#20231f';
  const onAccent = contrast(accent, ink) >= contrast(accent, '#ffffff') ? ink : '#ffffff';
  const onDark = contrast(accent, ink) >= 4.5 ? accent : defaultHomeConfig.theme.accent;
  return `.home-themed[data-accent="${accent}"]{--home-accent:${accent};--home-on-accent:${onAccent};--home-accent-on-dark:${onDark}}\n`;
}
