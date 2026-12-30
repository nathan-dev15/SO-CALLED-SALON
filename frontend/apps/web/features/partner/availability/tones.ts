import theme from '../calendar/theme.module.css';

/** The calendar's stylist colours, in the order the stylists are listed. */
export const cssTones = (index: number) => [theme.tone0, theme.tone1, theme.tone2, theme.tone3, theme.tone4, theme.tone5, theme.tone6][index % 7]!;
