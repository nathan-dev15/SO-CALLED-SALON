import {StatusBadge, istDateTime, money, type Column, type Tone} from '@salon/ui';
import {OutcomeButtons, isConfirmedAndPast} from '../../management/appointment-actions';
import type {Descriptor} from '../table-screen';

const badge: Record<string, {label: string; tone: Tone}> = {
  confirmed: {label: 'Confirmed', tone: 'info'},
  completed: {label: 'Completed', tone: 'ok'},
  cancelled: {label: 'Cancelled', tone: 'muted'},
  no_show: {label: 'No show', tone: 'bad'},
};

const columns: Column[] = [
  {key: 'starts_at', label: 'When', render: (row) => istDateTime(String(row.values.starts_at ?? ''))},
  {key: 'customer_name', label: 'Customer'},
  {key: 'stylist_name', label: 'Stylist'},
  {key: 'services', label: 'Services'},
  {key: 'status', label: 'Status', render: (row) => {
    const seen = badge[String(row.values.status)];
    return seen ? <StatusBadge label={seen.label} tone={seen.tone} /> : null;
  }},
  {key: 'total', label: 'Total', align: 'right', render: (row) => money(Number(row.values.total))},
];

export const appointmentsScreen: Descriptor = {
  slug: 'appointments',
  lead: 'Every booking at your salon, newest first.',
  fields: [],
  columns,
  empty: {title: 'No appointments yet', body: 'Bookings will show here once customers start booking.'},
  // Marking the outcome is the only write, and only on a confirmed appointment that has ended.
  actions: (row, canWrite) => (canWrite && isConfirmedAndPast(row) ? <OutcomeButtons id={row.id} /> : null),
};
