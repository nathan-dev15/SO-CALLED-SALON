import {describe, expect, it} from 'vitest';
import {adaptAdminResponse} from './adapt';

describe('adaptAdminResponse', () => {
  describe('dashboard slug', () => {
    it('converts flat AdminDashboard to metrics array', () => {
      const raw = {salons_pending: 2, salons_active: 15, salons_suspended: 1, total_customers: 300, bookings_last_30_days: 450};
      const result = adaptAdminResponse('dashboard', raw) as {metrics: {label: string; value: number}[]};
      expect(result.metrics).toHaveLength(5);
      expect(result.metrics[0]).toEqual({label: 'Salons pending approval', value: 2});
      expect(result.metrics[1]).toEqual({label: 'Active salons', value: 15});
      expect(result.metrics[2]).toEqual({label: 'Suspended salons', value: 1});
      expect(result.metrics[3]).toEqual({label: 'Total customers', value: 300});
      expect(result.metrics[4]).toEqual({label: 'Bookings (last 30 days)', value: 450});
    });

    it('skips unknown keys from dashboard response', () => {
      const raw = {salons_pending: 1, salons_active: 5, salons_suspended: 0, total_customers: 100, bookings_last_30_days: 20, extra_field: 99};
      const result = adaptAdminResponse('dashboard', raw) as {metrics: unknown[]};
      expect(result.metrics).toHaveLength(5);
    });

    it('handles zero values correctly', () => {
      const raw = {salons_pending: 0, salons_active: 0, salons_suspended: 0, total_customers: 0, bookings_last_30_days: 0};
      const result = adaptAdminResponse('dashboard', raw) as {metrics: {value: number}[]};
      expect(result.metrics.every(m => m.value === 0)).toBe(true);
    });

    it('passes through null for dashboard slug', () => {
      expect(adaptAdminResponse('dashboard', null)).toBeNull();
    });

    it('passes through array for dashboard slug', () => {
      const raw = [{id: '1'}];
      expect(adaptAdminResponse('dashboard', raw)).toBe(raw);
    });
  });

  describe('passthrough for non-dashboard slugs', () => {
    it('returns raw for tenants slug', () => {
      const raw = {rows: [{id: '1', values: {name: 'Salon A'}}]};
      expect(adaptAdminResponse('tenants', raw)).toBe(raw);
    });

    it('returns raw for users slug', () => {
      const raw = [{id: '1', name: 'User'}];
      expect(adaptAdminResponse('users', raw)).toBe(raw);
    });
  });
});

describe('reports slug', () => {
  const day = (revenue: string, bookings: number, new_salons: number) => ({id: 'd', values: {period: '2026-12-01', revenue, bookings, new_salons}});

  it('adds 30 day totals as metrics and keeps the rows', () => {
    const raw = {rows: [day('100.50', 2, 1), day('50.25', 3, 0)]};
    const result = adaptAdminResponse('reports', raw) as {rows: unknown[]; metrics: {label: string; value: string | number}[]};
    expect(result.rows).toBe(raw.rows);
    expect(result.metrics).toEqual([
      {label: 'Revenue (30 days)', value: '150.75'},
      {label: 'Bookings (30 days)', value: 5},
      {label: 'New salons (30 days)', value: 1},
    ]);
  });

  it('returns an empty report as zero totals and passes a non-object through', () => {
    const empty = adaptAdminResponse('reports', {rows: []}) as {metrics: {value: unknown}[]};
    expect(empty.metrics.map((m) => m.value)).toEqual(['0.00', 0, 0]);
    expect(adaptAdminResponse('reports', null)).toBeNull();
  });
});
