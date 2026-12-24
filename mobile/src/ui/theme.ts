/**
 * The native theme. The brand tokens are the web product's obsidian / lime / ivory
 * re-expressed as values: Tailwind utilities do not apply to React Native, so this is a
 * parallel expression of the same brand, not a shared file.
 *
 * M-B2 fills in the component styles that consume this. Only the shell owns this file.
 */

export const brand = {
  obsidian: '#0B0B0D',
  lime: '#C7F041',
  ivory: '#F7F5F0',
} as const;

export interface ThemeColors {
  readonly background: string;
  readonly surface: string;
  readonly text: string;
  readonly textMuted: string;
  readonly border: string;
  readonly accent: string;
  readonly onAccent: string;
  readonly danger: string;
  readonly onDanger: string;
}

export const lightColors: ThemeColors = {
  background: brand.ivory,
  surface: '#FFFFFF',
  text: brand.obsidian,
  textMuted: '#55555E',
  border: '#D9D6CE',
  accent: brand.lime,
  onAccent: brand.obsidian,
  danger: '#B3261E',
  onDanger: '#FFFFFF',
};

export const darkColors: ThemeColors = {
  background: brand.obsidian,
  surface: '#17171B',
  text: brand.ivory,
  textMuted: '#A3A3AD',
  border: '#2E2E35',
  accent: brand.lime,
  onAccent: brand.obsidian,
  danger: '#F2B8B5',
  onDanger: brand.obsidian,
};

/**
 * 44 px is the floor for anything tappable, on both platforms. A component enforces it; a
 * screen cannot opt out.
 */
export const MIN_TAP_TARGET = 44;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
} as const;

export const radius = {
  sm: 6,
  md: 12,
  pill: 999,
} as const;

export const typography = {
  title: { fontSize: 24, fontWeight: '700' },
  heading: { fontSize: 18, fontWeight: '600' },
  body: { fontSize: 16, fontWeight: '400' },
  caption: { fontSize: 13, fontWeight: '400' },
} as const;

export interface Theme {
  readonly colors: ThemeColors;
  readonly spacing: typeof spacing;
  readonly radius: typeof radius;
  readonly typography: typeof typography;
  readonly minTapTarget: number;
}

export function themeFor(scheme: 'light' | 'dark'): Theme {
  return {
    colors: scheme === 'dark' ? darkColors : lightColors,
    spacing,
    radius,
    typography,
    minTapTarget: MIN_TAP_TARGET,
  };
}
