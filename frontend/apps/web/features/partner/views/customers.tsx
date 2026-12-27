import {istDateTime, type Column} from '@salon/ui';
import type {Descriptor} from '../table-screen';

const columns: Column[] = [
  {key: 'name', label: 'Customer'},
  {key: 'email', label: 'Email'},
  {key: 'appointment_count', label: 'Visits', align: 'right'},
  {key: 'last_appointment_at', label: 'Last visit', render: (row) => istDateTime(String(row.values.last_appointment_at ?? ''))},
];

export const customersScreen: Descriptor = {
  slug: 'customers',
  lead: 'Everyone who has booked at your salon.',
  fields: [],
  columns,
  empty: {title: 'No customers yet', body: 'Customers appear here after their first booking.'},
};
