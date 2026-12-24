/**
 * Answers of the owner list routes exactly as the backend's response models send them. The mock backend and
 * older fixtures left out fields the real API sends (`services`, `currency`, `customer_email`), so a screen
 * could pass its tests and still fail on real data. Every field of the model is present; a Decimal is a string.
 */

/** GET /api/v1/partner/appointments: a bare array of OwnerAppointmentRow (backend/app/modules/booking/owner_schemas.py). */
export const ownerAppointments = [
  {
    id: '3f0c8a52-6d0e-4a55-9a8e-0f6c1f6f2a01',
    starts_at: '2026-12-26T10:00:00+05:30',
    ends_at: '2026-12-26T11:30:00+05:30',
    status: 'confirmed',
    total: '1300.00',
    currency: 'INR',
    stylist_name: 'Asha',
    customer_name: 'Meena Raman',
    customer_email: 'meena@example.com',
    services: ['Haircut', 'Colour'],
  },
  {
    // A customer who deleted the account: anonymised (name "Deleted account", no email), the appointment stays.
    id: '9b1d4c77-2a3e-4f08-b6c5-7d8e9f0a1b02',
    starts_at: '2026-12-27T15:00:00+05:30',
    ends_at: '2026-12-27T15:45:00+05:30',
    status: 'completed',
    total: '500.00',
    currency: 'INR',
    stylist_name: 'Ravi',
    customer_name: 'Deleted account',
    customer_email: null,
    services: ['Haircut'],
  },
];

/** GET /api/v1/partner/customers: a bare array of CustomerRow (backend/app/modules/booking/dashboard_schemas.py). */
export const ownerCustomers = [
  {
    id: '6c2e9d10-5b7a-4c3f-8e21-1a2b3c4d5e01',
    name: 'Meena Raman',
    email: 'meena@example.com',
    appointment_count: 2,
    last_appointment_at: '2026-12-26T10:00:00+05:30',
  },
  {
    // Anonymised when the customer deleted the account; the customer stays in the owner's list.
    id: '0d4f7a93-8c1b-4e62-9f35-2b3c4d5e6f02',
    name: 'Deleted account',
    email: null,
    appointment_count: 1,
    last_appointment_at: '2026-12-27T15:00:00+05:30',
  },
];
