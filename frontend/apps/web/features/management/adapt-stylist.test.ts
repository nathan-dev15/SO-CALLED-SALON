import {describe, expect, it} from 'vitest';
import {adaptStylistResponse} from './adapt-stylist';

describe('adaptStylistResponse', () => {
  describe('dashboard slug', () => {
    it('converts flat StylistDashboard to metrics array', () => {
      const raw = {today_count: 3, next_7_days_count: 10};
      const result = adaptStylistResponse('dashboard', raw) as {metrics: {label: string; value: number}[]};
      expect(result.metrics).toHaveLength(2);
      expect(result.metrics[0]).toEqual({label: "Today's appointments", value: 3});
      expect(result.metrics[1]).toEqual({label: 'Upcoming (7 days)', value: 10});
    });

    it('skips unknown keys from dashboard response', () => {
      const raw = {today_count: 1, next_7_days_count: 2, unknown_field: 99};
      const result = adaptStylistResponse('dashboard', raw) as {metrics: unknown[]};
      expect(result.metrics).toHaveLength(2);
    });

    it('passes through non-object for dashboard slug', () => {
      expect(adaptStylistResponse('dashboard', null)).toBeNull();
      expect(adaptStylistResponse('dashboard', [1, 2])).toEqual([1, 2]);
    });
  });

  describe('appointments slug', () => {
    it('converts StylistAppointmentRow array to rows', () => {
      const raw = [
        {id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890', starts_at: '2026-12-20T10:00:00+05:30', ends_at: '2026-12-20T11:00:00+05:30', status: 'confirmed', customer_first_name: 'Alice', services: ['Haircut', 'Color']},
      ];
      const result = adaptStylistResponse('appointments', raw) as {rows: {id: string; values: Record<string, unknown>}[]};
      expect(result.rows).toHaveLength(1);
      expect(result.rows[0].id).toBe('a1b2c3d4-e5f6-7890-abcd-ef1234567890');
      expect(result.rows[0].values.customer_first_name).toBe('Alice');
      expect(result.rows[0].values.services).toBe('Haircut, Color');
      expect(result.rows[0].values.status).toBe('confirmed');
      expect('id' in result.rows[0].values).toBe(false);
    });

    it('handles single-service appointment', () => {
      const raw = [{id: 'id-1', starts_at: 't', ends_at: 't', status: 'confirmed', customer_first_name: 'Bob', services: ['Haircut']}];
      const result = adaptStylistResponse('appointments', raw) as {rows: {values: Record<string, unknown>}[]};
      expect(result.rows[0].values.services).toBe('Haircut');
    });

    it('handles empty services array', () => {
      const raw = [{id: 'id-1', starts_at: 't', ends_at: 't', status: 'confirmed', customer_first_name: 'Carol', services: []}];
      const result = adaptStylistResponse('appointments', raw) as {rows: {values: Record<string, unknown>}[]};
      expect(result.rows[0].values.services).toBe('');
    });

    it('returns empty rows for empty array', () => {
      const result = adaptStylistResponse('appointments', []) as {rows: unknown[]};
      expect(result.rows).toHaveLength(0);
    });
  });

  describe('calendar slug', () => {
    it('renames starts_at/ends_at to start/end and injects stylist fields', () => {
      const raw = [{id: 'ev-1', title: 'Haircut - Alice', starts_at: '2026-12-20T10:00:00+05:30', ends_at: '2026-12-20T11:00:00+05:30', status: 'confirmed'}];
      const result = adaptStylistResponse('calendar', raw) as {events: Record<string, unknown>[]};
      expect(result.events[0].start).toBe('2026-12-20T10:00:00+05:30');
      expect(result.events[0].end).toBe('2026-12-20T11:00:00+05:30');
      expect(result.events[0].stylist_id).toBe('');
      expect(result.events[0].stylist_name).toBe('');
      expect(result.events[0].title).toBe('Haircut - Alice');
      expect(result.events[0].status).toBe('confirmed');
    });

    it('returns empty events for empty array', () => {
      const result = adaptStylistResponse('calendar', []) as {events: unknown[]};
      expect(result.events).toHaveLength(0);
    });
  });

  describe('passthrough for unhandled slugs', () => {
    it('returns raw for availability slug', () => {
      const raw = {day: 'Monday', start: '09:00', end: '17:00'};
      expect(adaptStylistResponse('availability', raw)).toBe(raw);
    });

    it('returns raw for profile slug', () => {
      const raw = {name: 'Jane', phone: '999'};
      expect(adaptStylistResponse('profile', raw)).toBe(raw);
    });
  });
});
