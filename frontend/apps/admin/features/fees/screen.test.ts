import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {readPolicy} from './read';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => { throw new Error('NOT_FOUND'); }}));

const session = {body: {role: 'SUPER_ADMIN', mfa_verified: true, permissions: ['super_admin.fees.read']}};
const policy = {rows: [{id: 'a', values: {from_amount: '0.00', fee: '30.00'}}], launch_waiver: false};

beforeEach(() => jar.get.mockReturnValue({value: 'test-token'}));

describe('readPolicy', () => {
  it('reads the slabs and the waiver', async () => {
    stubBackend({SESSION_ENDPOINT: session, SUPER_ADMIN_FEES_PATH: {body: policy}});
    await expect(readPolicy()).resolves.toEqual({data: policy, canWrite: false});
  });

  it.each([{body: {}, status: 500}, {body: {rows: []}}])('shows nothing for %j', async (reply) => {
    stubBackend({SESSION_ENDPOINT: session, SUPER_ADMIN_FEES_PATH: reply});
    await expect(readPolicy()).resolves.toEqual({data: null, canWrite: false});
  });
});
