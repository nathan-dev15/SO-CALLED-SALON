/**
 * Tests for the owner response adapter (S5-T3).
 *
 * adaptOwnerResponse is a pure function — no server-only imports — so it can
 * be tested without the stubBackend / next-mocking scaffolding that the other
 * management tests need.
 */
import {describe, expect, it} from 'vitest';
import {adaptOwnerResponse} from './adapt';

// ---------------------------------------------------------------------------
// dashboard
// ---------------------------------------------------------------------------

describe('adaptOwnerResponse — dashboard', () => {
  const raw = {
    today_count: 3,
    next_7_days_count: 10,
    month_completed: 20,
    month_cancelled: 2,
    month_no_show: 1,
    month_booked_value: '15000.00',
    currency: 'INR',
  };

  it('converts the flat object to a metrics array', () => {
    const result = adaptOwnerResponse('dashboard', raw) as {metrics: {label: string; value: unknown}[]};
    expect(result.metrics).toBeInstanceOf(Array);
    expect(result.metrics.length).toBeGreaterThanOrEqual(5);
  });

  it('maps today_count to "Today\'s appointments"', () => {
    const result = adaptOwnerResponse('dashboard', raw) as {metrics: {label: string; value: unknown}[]};
    const m = result.metrics.find(x => x.label === "Today's appointments");
    expect(m?.value).toBe(3);
  });

  it('maps month_booked_value to "Month revenue (₹)"', () => {
    const result = adaptOwnerResponse('dashboard', raw) as {metrics: {label: string; value: unknown}[]};
    const m = result.metrics.find(x => x.label === 'Month revenue (₹)');
    expect(m?.value).toBe('15000.00');
  });

  it('passes through an array unchanged (wrong slug)', () => {
    expect(adaptOwnerResponse('dashboard', [1, 2])).toEqual([1, 2]);
  });

  it('passes through null unchanged', () => {
    expect(adaptOwnerResponse('dashboard', null)).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// appointments / customers (array → {rows})
// ---------------------------------------------------------------------------

describe('adaptOwnerResponse — appointments', () => {
  // Every field of OwnerAppointmentRow (backend/app/modules/booking/owner_schemas.py).
  const appt = {
    id: 'uuid-1',
    starts_at: '2024-01-15T10:00:00+05:30',
    ends_at: '2024-01-15T11:00:00+05:30',
    status: 'confirmed',
    total: '300.00',
    currency: 'INR',
    stylist_name: 'Asha',
    customer_name: 'Alice',
    customer_email: 'alice@example.com',
    services: ['Haircut', 'Colour'],
  };

  it('wraps each item in {id, values}', () => {
    const result = adaptOwnerResponse('appointments', [appt]) as {rows: {id: string; values: object}[]};
    expect(result.rows).toHaveLength(1);
    expect(result.rows[0].id).toBe('uuid-1');
    expect(result.rows[0].values).toMatchObject({starts_at: '2024-01-15T10:00:00+05:30', status: 'confirmed'});
  });

  it('joins the services array into one text and keeps every other value', () => {
    const result = adaptOwnerResponse('appointments', [appt]) as {rows: unknown[]};
    expect(result.rows[0]).toEqual({
      id: 'uuid-1',
      values: {
        starts_at: '2024-01-15T10:00:00+05:30',
        ends_at: '2024-01-15T11:00:00+05:30',
        status: 'confirmed',
        total: '300.00',
        currency: 'INR',
        stylist_name: 'Asha',
        customer_name: 'Alice',
        customer_email: 'alice@example.com',
        services: 'Haircut, Colour',
      },
    });
  });

  it.each([
    [[], ''],
    [['Haircut'], 'Haircut'],
    [['Haircut', 'Colour', 'Spa'], 'Haircut, Colour, Spa'],
  ])('writes the services %j as %j', (services, text) => {
    const result = adaptOwnerResponse('appointments', [{...appt, services}]) as {rows: {values: Record<string, unknown>}[]};
    expect(result.rows[0].values.services).toBe(text);
  });

  it('leaves only scalar values, which is all a row may hold', () => {
    const result = adaptOwnerResponse('appointments', [appt, {...appt, id: 'uuid-2', customer_email: null, services: []}]) as {
      rows: {values: Record<string, unknown>}[];
    };
    const scalar = (value: unknown) => value === null || ['string', 'number', 'boolean'].includes(typeof value);
    expect(result.rows.flatMap(({values}) => Object.values(values)).filter(value => !scalar(value))).toEqual([]);
  });

  it('keeps a missing customer email (a deleted account) as null', () => {
    const result = adaptOwnerResponse('appointments', [{...appt, customer_email: null}]) as {rows: {values: Record<string, unknown>}[]};
    expect(result.rows[0].values.customer_email).toBeNull();
  });

  it('does not change the response it was given', () => {
    const body = [structuredClone(appt)];
    adaptOwnerResponse('appointments', body);
    expect(body).toEqual([appt]);
  });

  it('produces an empty rows array for an empty list', () => {
    const result = adaptOwnerResponse('appointments', []) as {rows: unknown[]};
    expect(result.rows).toEqual([]);
  });

  it('applies the same transform for customers', () => {
    const c = {id: 'cid', name: 'Alice', email: 'a@example.com', appointment_count: 3, last_appointment_at: '2024-01-10T09:00:00Z'};
    const result = adaptOwnerResponse('customers', [c]) as {rows: {id: string; values: object}[]};
    expect(result.rows[0].id).toBe('cid');
    expect(result.rows[0].values).toMatchObject({name: 'Alice', appointment_count: 3});
  });

  it('passes through a non-array unchanged', () => {
    expect(adaptOwnerResponse('appointments', {rows: []})).toEqual({rows: []});
  });
});

// ---------------------------------------------------------------------------
// customers: one who deleted the account has no email
// ---------------------------------------------------------------------------

describe('adaptOwnerResponse — customers', () => {
  // Every field of CustomerRow (backend/app/modules/booking/dashboard_schemas.py).
  const customer = {id: 'cid', name: 'Alice', email: 'a@example.com', appointment_count: 3, last_appointment_at: '2024-01-10T09:00:00Z'};
  const deleted = {id: 'cid-2', name: 'Deleted account', email: null, appointment_count: 1, last_appointment_at: '2024-01-11T09:00:00Z'};
  type Rows = {rows: {id: string; values: Record<string, unknown>}[]};

  it('writes the missing email of a deleted account as an empty text and keeps the other emails', () => {
    const result = adaptOwnerResponse('customers', [customer, deleted]) as Rows;
    expect(result.rows.map(row => row.values.email)).toEqual(['a@example.com', '']);
  });

  it('keeps every other value of that customer', () => {
    const result = adaptOwnerResponse('customers', [deleted]) as Rows;
    expect(result.rows[0]).toEqual({
      id: 'cid-2',
      values: {name: 'Deleted account', email: '', appointment_count: 1, last_appointment_at: '2024-01-11T09:00:00Z'},
    });
  });

  it('does not make up an email the answer left out', () => {
    const noEmail = {id: 'cid-3', name: 'Bob', appointment_count: 0, last_appointment_at: '2024-01-12T09:00:00Z'};
    const result = adaptOwnerResponse('customers', [noEmail]) as Rows;
    expect(result.rows[0].values).not.toHaveProperty('email');
  });

  it('does not change the response it was given', () => {
    const body = [structuredClone(deleted)];
    adaptOwnerResponse('customers', body);
    expect(body).toEqual([deleted]);
  });
});

// ---------------------------------------------------------------------------
// calendar / stylist-calendar (array → {events} with start/end rename)
// ---------------------------------------------------------------------------

describe('adaptOwnerResponse — calendar', () => {
  const ev = {
    id: 'evt-1',
    title: 'Haircut - Alice',
    starts_at: '2024-01-15T10:00:00+05:30',
    ends_at: '2024-01-15T11:00:00+05:30',
    stylist_id: 'sid',
    stylist_name: 'Asha',
    status: 'confirmed',
  };

  it('renames starts_at → start and ends_at → end', () => {
    const result = adaptOwnerResponse('calendar', [ev]) as {events: Record<string, unknown>[]};
    expect(result.events[0].start).toBe('2024-01-15T10:00:00+05:30');
    expect(result.events[0].end).toBe('2024-01-15T11:00:00+05:30');
  });

  it('keeps the original starts_at / ends_at fields too', () => {
    const result = adaptOwnerResponse('calendar', [ev]) as {events: Record<string, unknown>[]};
    expect(result.events[0].starts_at).toBe('2024-01-15T10:00:00+05:30');
  });

  it('applies the same transform for stylist-calendar', () => {
    const result = adaptOwnerResponse('stylist-calendar', [ev]) as {events: Record<string, unknown>[]};
    expect(result.events[0].start).toBe('2024-01-15T10:00:00+05:30');
  });

  it('passes through a non-array unchanged', () => {
    expect(adaptOwnerResponse('calendar', null)).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// unknown slug — pass through
// ---------------------------------------------------------------------------

describe('adaptOwnerResponse — passthrough for known Phase 3 slugs', () => {
  it('leaves rows format untouched for services', () => {
    const body = {rows: [{id: '1', values: {name: 'Haircut'}}]};
    expect(adaptOwnerResponse('services', body)).toBe(body);
  });
});

describe('owner subscription (GET /api/v1/partner/subscriptions)', () => {
  const raw = {rows: [{id: 's1', values: {plan_name: 'Starter', billing_interval: 'monthly', price: '999.00', subscription_status: 'active'}}]};

  it('shows the plan, price, billing interval and status as metrics and keeps the row', () => {
    const result = adaptOwnerResponse('subscriptions', raw) as {rows: unknown[]; metrics: {label: string; value: string}[]};
    expect(result.rows).toBe(raw.rows);
    expect(result.metrics).toEqual([
      {label: 'Plan', value: 'Starter'},
      {label: 'Price (₹)', value: '999.00'},
      {label: 'Billing', value: 'monthly'},
      {label: 'Status', value: 'active'},
    ]);
  });

  it('leaves out an empty plan name (a trial has no plan) and passes other shapes through', () => {
    const trial = {rows: [{id: 's1', values: {plan_name: '', billing_interval: '', price: '0', subscription_status: 'trial'}}]};
    const result = adaptOwnerResponse('subscriptions', trial) as {metrics: {label: string}[]};
    expect(result.metrics.map((m) => m.label)).toEqual(['Price (₹)', 'Status']);
    expect(adaptOwnerResponse('subscriptions', null)).toBeNull();
    expect(adaptOwnerResponse('subscriptions', {rows: []})).toEqual({rows: []});
  });
});
