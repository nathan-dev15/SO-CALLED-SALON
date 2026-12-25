import {render} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import * as icons from './icons';

const all = Object.entries(icons).filter(([name]) => name.endsWith('Icon'));

describe('the icon set', () => {
  it('covers every screen the portals have', () => {
    expect(all.length).toBeGreaterThanOrEqual(20);
    for (const name of ['DashboardIcon', 'SalonIcon', 'UsersIcon', 'StylistIcon', 'CalendarIcon', 'PlanIcon', 'SubscriptionIcon', 'CategoryIcon', 'AuditIcon', 'ReportIcon', 'SettingsIcon', 'FileIcon', 'SessionIcon', 'SearchIcon', 'FilterIcon', 'ChevronIcon', 'ArrowIcon', 'CheckIcon', 'WarningIcon', 'CloseIcon', 'MenuIcon'])
      expect(Object.keys(icons)).toContain(name);
  });

  it('is decorative, takes the text colour and sets no inline style', () => {
    for (const [name, Icon] of all) {
      const {container} = render(<Icon />);
      const svg = container.querySelector('svg');
      expect(svg, name).not.toBeNull();
      expect(svg, name).toHaveAttribute('aria-hidden', 'true');
      expect(svg?.getAttribute('stroke'), name).toBe('currentColor');
      expect(svg?.getAttribute('focusable'), name).toBe('false');
      expect(svg?.querySelector('[style]'), name).toBeNull();
      expect(container.querySelector('[style]'), name).toBeNull();
      expect(svg?.children.length, name).toBeGreaterThan(0);
    }
  });

  it('takes its size from Tailwind classes, not from a style attribute', () => {
    const {container} = render(<icons.SearchIcon className="h-6 w-6" />);
    expect(container.querySelector('svg')).toHaveClass('h-6', 'w-6');
    expect(container.querySelector('svg')).not.toHaveAttribute('width');
  });

  it('needs no icon font: every icon is drawn inline', () => {
    const {container} = render(<icons.MenuIcon />);
    expect(container.querySelector('svg')?.getAttribute('viewBox')).toBe('0 0 24 24');
  });
});
