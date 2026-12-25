import {render, screen} from '@testing-library/react';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import Profile from './profile/page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar, headers: async () => new Headers()}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NOT_FOUND');
  },
  useRouter: () => ({refresh: vi.fn()}),
}));

const me = {name: 'Asha Rao', email: 'asha@example.test', phone: '9000000000'};
const stored = {
  id: '7f1d6b9e-0c2a-4f1a-9f3a-2b1c5d4e6a70',
  original_name: 'reference.png',
  content_type: 'image/png',
  size: 2048,
  created_at: '2026-12-25T04:30:00Z',
};

describe('the customer profile page', () => {
  beforeEach(() => {
    jar.get.mockReturnValue({value: 'test-token'});
  });

  it('offers the upload field alongside the files already kept', async () => {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
      CUSTOMER_PROFILE_PATH: {body: me},
      UPLOADS_PATH: {body: {items: [stored]}},
    });
    render(await Profile());

    expect(screen.getByRole('heading', {name: 'My files'})).toBeInTheDocument();
    expect(screen.getByLabelText('Upload an image or PDF')).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Download reference.png'})).toBeInTheDocument();
  });

  it('hides the whole panel while file storage is switched off, and keeps the profile working', async () => {
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'CUSTOMER'}},
      CUSTOMER_PROFILE_PATH: {body: me},
      UPLOADS_PATH: {body: {error: {code: 'unavailable'}}, status: 503},
    });
    render(await Profile());

    expect(screen.queryByRole('heading', {name: 'My files'})).toBeNull();
    expect(screen.queryByLabelText('Upload an image or PDF')).toBeNull();
    // The page itself is unaffected: the profile form and the account panel are both still there.
    expect(screen.getByDisplayValue('Asha Rao')).toBeInTheDocument();
    expect(screen.getByRole('heading', {name: 'Close my account'})).toBeInTheDocument();
  });
});
