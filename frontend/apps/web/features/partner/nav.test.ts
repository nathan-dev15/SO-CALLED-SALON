import {describe, expect, it, vi} from 'vitest';
import {ownerNav} from './nav';

const redirect = vi.hoisted(() => vi.fn());
vi.mock('next/navigation', () => ({redirect, notFound: vi.fn()}));

describe('availability', () => {
  it('replaces the stylist day off item in the Team group', () => {
    const team = ownerNav(['tenant_admin.working-hours.read', 'tenant_admin.holidays.read', 'tenant_admin.stylist-day-off.read']).find((group) => group.label === 'Team');
    expect(team?.items.map((item) => item.href)).toEqual(['/partner/working-hours', '/partner/availability', '/partner/holidays']);
  });
});

describe('stylist calendar', () => {
  it('is not in the owner side menu', () => {
    const slugs = ownerNav(['tenant_admin.calendar.read', 'tenant_admin.stylist-calendar.read']).flatMap((group) => group.items.map((item) => item.slug));
    expect(slugs).toEqual(['calendar']);
  });

  it('redirects to the calendar', async () => {
    const {default: Page} = await import('../../app/partner/(console)/stylist-calendar/page');
    Page();
    expect(redirect).toHaveBeenCalledWith('/partner/calendar');
  });
});
