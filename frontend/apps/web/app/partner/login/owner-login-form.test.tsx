import {describe, it, expect, vi} from 'vitest';
import {render, screen, fireEvent} from '@testing-library/react';

// The real action is a server function; the form only needs it to exist to bind at module load.
vi.mock('../../../lib/actions', () => ({signIn: vi.fn(() => '')}));

import {OwnerLoginForm} from './owner-login-form';

describe('OwnerLoginForm', () => {
  it('renders the email-or-user-id and password fields', () => {
    render(<OwnerLoginForm />);
    // A branch signs in here too, so the field takes an email or a User ID.
    expect(screen.getByLabelText('Email or User ID')).toBeDefined();
    expect(screen.getByLabelText('Password')).toBeDefined();
  });

  it('starts with the password hidden and reveals it on Show', () => {
    render(<OwnerLoginForm />);
    const pw = screen.getByLabelText('Password') as HTMLInputElement;
    expect(pw.type).toBe('password');
    const toggle = screen.getByRole('button', {name: 'Show'});
    fireEvent.click(toggle);
    expect(pw.type).toBe('text');
    expect(screen.getByRole('button', {name: 'Hide'})).toBeDefined();
    fireEvent.click(screen.getByRole('button', {name: 'Hide'}));
    expect(pw.type).toBe('password');
  });
});
