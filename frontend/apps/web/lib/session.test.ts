import {describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {validateToken} from './session';

vi.mock('next/headers', () => ({cookies: async () => ({get: vi.fn()}), headers: async () => new Headers()}));

const stylist = {role: 'STYLIST', display_name: 'Asha', permissions: ['stylist.dashboard.read']};
const read = (body: unknown) => {
  stubBackend({SESSION_ENDPOINT: {body}});
  return validateToken('test-token');
};

describe('the session the backend returns', () => {
  it.each(['active', 'suspended'] as const)('keeps the salon status "%s" that a stylist is given', async salon_status => {
    await expect(read({...stylist, salon_status})).resolves.toEqual({...stylist, salon_status});
  });

  it.each([
    ['a salon owner', {role: 'TENANT_ADMIN', display_name: 'Owner', permissions: ['tenant_admin.salon.read']}],
    ['a customer', {role: 'CUSTOMER', permissions: []}],
    ['the Super Admin', {role: 'SUPER_ADMIN', mfa_verified: true, permissions: []}],
    ['a stylist whose salon cannot be read', stylist],
  ])('has no salon status for %s, to whom the backend sends none', async (_who, body) => {
    const session = await read(body);
    expect(session).toEqual(body);
    expect(session).not.toHaveProperty('salon_status');
  });

  it('accepts a null salon status', async () => {
    await expect(read({...stylist, salon_status: null})).resolves.toEqual({...stylist, salon_status: null});
  });

  // The banner is a notice, not a gate: a status this app cannot read must not sign the stylist out.
  it.each(['trial', 'closed', '', 7, true, {}])('drops the salon status %j it does not know and keeps the session', async salon_status => {
    const session = await read({...stylist, salon_status});
    expect(session).toEqual(stylist);
    expect(session?.salon_status).toBeUndefined();
  });

  it('still refuses a response without a known role, whatever its salon status', async () => {
    await expect(read({permissions: [], salon_status: 'suspended'})).resolves.toBeNull();
    await expect(read({role: 'OWNER', permissions: [], salon_status: 'suspended'})).resolves.toBeNull();
  });
});
