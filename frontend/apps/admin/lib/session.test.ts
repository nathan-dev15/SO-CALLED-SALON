import {describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../test/stub-backend';
import {validateToken} from './session';

vi.mock('next/headers', () => ({cookies: async () => ({get: vi.fn()}), headers: async () => new Headers()}));

const read = (body: unknown) => {
  stubBackend({SESSION_ENDPOINT: {body}});
  return validateToken('test-token');
};

// The backend gives `salon_status` to a stylist only. The admin app does not use it and must not be disturbed by it.
describe('admin session when the backend adds a salon status', () => {
  it('reads the Super Admin session exactly as before and leaves the field out', async () => {
    const admin = {role: 'SUPER_ADMIN', mfa_verified: true, display_name: 'Root', permissions: ['super_admin.users.read']};
    await expect(read(admin)).resolves.toEqual(admin);
    await expect(read({...admin, salon_status: 'suspended'})).resolves.toEqual(admin);
  });

  it('still reads a stylist as a stylist, so the role check on admin sign-in refuses it', async () => {
    const session = await read({role: 'STYLIST', permissions: [], salon_status: 'suspended'});
    expect(session).toEqual({role: 'STYLIST', permissions: []});
  });
});
