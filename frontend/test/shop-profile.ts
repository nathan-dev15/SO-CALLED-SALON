/** GET /api/v1/partner/salon and /salon/categories, as the contract in docs/superpowers/specs/2026-12-29-shop-profile-design.md words them. */
export const SALON_ID = '3f2b8c1e-9d4a-4f6b-8a2c-1e5d7f9b0c3a';
export const LISTING_ID = '6c2e9d10-5b7a-4c3f-8e21-1a2b3c4d5e01';
export const LOGO_ID = '0d4f7a93-8c1b-4e62-9f35-2b3c4d5e6f02';
export const NEW_ID = '9b1d4c77-2a3e-4f08-b6c5-7d8e9f0a1b02';
export const HAIR_ID = '11111111-1111-4111-8111-111111111111';
export const SPA_ID = '22222222-2222-4222-8222-222222222222';

export const salonValues = {
  name: 'Asha Salon', address: '1 Main Road', phone: '+91 90000 00000', city: 'Chennai', area: 'Adyar', state: 'Tamil Nadu',
  postal_code: '600020', description: 'Cuts and colour.', chairs: 4, category_id: HAIR_ID, category: 'Hair salon',
  logo_upload_id: '', banner_upload_id: '', listing_id: LISTING_ID,
};
export const salonBody = (values: Partial<typeof salonValues> = {}) => ({rows: [{id: SALON_ID, values: {...salonValues, ...values}}]});
export const categoriesBody = {rows: [{id: HAIR_ID, values: {name: 'Hair salon'}}, {id: SPA_ID, values: {name: 'Spa'}}]};
